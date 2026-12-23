"""Host aliases and Defuddle addresses for article links."""

from __future__ import annotations

from typing import NamedTuple
from urllib.parse import urlsplit

_DEFUDDLE_HOST = "defuddle.md"
_HOST_ALIASES = {"twitter.com": "x.com"}


class ArticleAddress(NamedTuple):
    """Where an article lives, whichever equivalent link was used to reach it."""

    host: str
    path: str
    query: str


def resolve_article_address(url: str) -> ArticleAddress:
    """Return the article's own address, unwrapping Defuddle links and host aliases."""
    url = url.strip()
    parts = urlsplit(url if "://" in url else f"https://{url}")
    host = _plain_host(parts.netloc)
    path = parts.path
    if host == _DEFUDDLE_HOST and "." in path.lstrip("/").split("/", 1)[0]:
        wrapped_host, _, path = path.lstrip("/").partition("/")
        host = _plain_host(wrapped_host)
        path = f"/{path}"
    return ArticleAddress(_HOST_ALIASES.get(host, host), path, parts.query)


def defuddle_url_for(url: str) -> str | None:
    """Return the Defuddle URL for X and Defuddle links, or None for other links."""
    if url.startswith(f"https://{_DEFUDDLE_HOST}/"):
        return url
    address = resolve_article_address(url)
    if address.host == "x.com":
        return f"https://{_DEFUDDLE_HOST}/{address.host}{address.path}"
    return None


def _plain_host(host: str) -> str:
    return host.lower().removeprefix("www.")
