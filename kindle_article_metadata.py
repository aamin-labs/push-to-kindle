"""Persistence adapter for Kindle article snippets."""

from __future__ import annotations

from pathlib import Path

from json_dict_store import JsonDictStore


class KindleArticleMetadataStore:
    """Persist Kindle article snippets in a JSON map."""

    def __init__(
        self,
        json_store: JsonDictStore | None = None,
        snippets_path: Path | None = None,
    ):
        self._json_store = json_store or JsonDictStore()
        self._snippets_path = snippets_path or (
            Path.home() / "logs" / "kindle-snippets.json"
        )

    def save_kindle_article_snippet(self, *, title: str, markdown: str) -> None:
        """Save up to 200 plain-text characters for a Kindle article title."""
        if not markdown:
            return
        snippet = self._extract_kindle_article_snippet(markdown)
        if snippet:
            self._json_store.update_json_dict(self._snippets_path, title, snippet)

    @staticmethod
    def _extract_kindle_article_snippet(markdown: str, max_chars: int = 200) -> str:
        lines = []
        for line in markdown.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            lines.append(line)
            if len(lines) == 2:
                break
        snippet = " ".join(lines)
        return snippet[:max_chars] + ("…" if len(snippet) > max_chars else "")
