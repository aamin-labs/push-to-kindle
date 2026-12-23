"""Register of article links already sent to Kindle, used to catch repeat sends."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

_TRACKING_PARAMETERS = {"fbclid", "gclid", "mc_cid", "mc_eid"}
_X_TRACKING_PARAMETERS = {"s", "t"}


@dataclass(frozen=True)
class SentLink:
    """One link accepted for Kindle delivery, with local ISO 8601 send times."""

    url: str
    title: str
    first_sent: str
    last_sent: str


class LinkAlreadySentError(Exception):
    """Raised before fetching when a link is already in the register."""

    def __init__(self, sent_link: SentLink):
        self.sent_link = sent_link
        sent = datetime.fromisoformat(sent_link.last_sent)
        super().__init__(
            f"Already sent on {sent.day} {sent:%b %Y}: {sent_link.title or sent_link.url}"
        )


def normalize_link(url: str) -> str:
    """Return the key under which equivalent links to one article match."""
    url = url.strip()
    parts = urlsplit(url if "://" in url else f"https://{url}")
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path
    if host == "defuddle.md" and "." in path.lstrip("/").split("/", 1)[0]:
        host, _, path = path.lstrip("/").partition("/")
        host = host.lower().removeprefix("www.")
        path = f"/{path}"
    if host == "twitter.com":
        host = "x.com"

    ignored = _TRACKING_PARAMETERS | (
        _X_TRACKING_PARAMETERS if host == "x.com" else set()
    )
    kept = []
    for parameter in parts.query.split("&"):
        name = parameter.split("=", 1)[0].lower()
        if parameter and name not in ignored and not name.startswith("utm_"):
            kept.append(parameter)
    query = f"?{'&'.join(kept)}" if kept else ""
    return f"{host}{path.rstrip('/')}{query}"


class SentLinkRegister:
    """Store sent links in a readable JSON file, refusing to use a damaged one."""

    def __init__(self, path: Path):
        self._path = path

    def find_sent_link(self, url: str) -> SentLink | None:
        """Return the earlier send of an equivalent link, if there was one."""
        return self._load().get(normalize_link(url))

    def record_sent_link(self, url: str, title: str) -> None:
        """Add a sent link, or update its latest send date and title."""
        links = self._load()
        key = normalize_link(url)
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        earlier = links.get(key)
        links[key] = SentLink(
            url=url.strip(),
            title=title,
            first_sent=earlier.first_sent if earlier else now,
            last_sent=now,
        )
        self._save(links)

    def _load(self) -> dict[str, SentLink]:
        try:
            text = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        except OSError as exc:
            raise RuntimeError(f"Sent-link register cannot be read: {exc}") from exc
        try:
            links = {key: SentLink(**entry) for key, entry in json.loads(text).items()}
            for link in links.values():
                datetime.fromisoformat(link.last_sent)
            return links
        except (AttributeError, TypeError, ValueError) as exc:
            raise RuntimeError(
                f"Sent-link register is damaged, so nothing was sent. "
                f"Repair or move {self._path}: {exc}"
            ) from exc

    def _save(self, links: dict[str, SentLink]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # Replace atomically so an interrupted write cannot damage the register.
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=self._path.parent,
            prefix=f".{self._path.name}.",
            delete=False,
        ) as file:
            temporary_path = Path(file.name)
            json.dump(
                {key: asdict(link) for key, link in links.items()},
                file,
                ensure_ascii=False,
                indent=2,
            )
        try:
            temporary_path.replace(self._path)
        except OSError:
            temporary_path.unlink(missing_ok=True)
            raise


def load_sent_link_register() -> SentLinkRegister:
    """Open the configured register, defaulting to iCloud Drive so Macs share it."""
    configured = os.getenv("KINDLE_SENT_LINKS_PATH")
    if configured:
        return SentLinkRegister(Path(configured).expanduser())
    icloud = Path.home() / "Library/Mobile Documents/com~apple~CloudDocs"
    if icloud.is_dir():
        return SentLinkRegister(icloud / "App Data/push-to-kindle/sent-links.json")
    return SentLinkRegister(Path.home() / "logs/kindle-sent-links.json")
