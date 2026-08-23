"""Persistence adapter for Kindle article snippets and Bear note mappings."""

from __future__ import annotations

from pathlib import Path

from bear_callback_client import BearNoteId
from json_dict_store import JsonDictStore


class KindleArticleMetadataStore:
    """Persist Kindle article snippets and Bear note IDs in separate JSON maps."""

    def __init__(
        self,
        json_store: JsonDictStore | None = None,
        snippets_path: Path | None = None,
        bear_map_path: Path | None = None,
    ):
        self._json_store = json_store or JsonDictStore()
        self._snippets_path = snippets_path or (
            Path.home() / "logs" / "kindle-snippets.json"
        )
        self._bear_map_path = bear_map_path or (
            Path.home() / "logs" / "kindle-bear-map.json"
        )

    def save_kindle_article_snippet(self, *, title: str, markdown: str) -> None:
        """Save up to 200 plain-text characters for a Kindle article title."""
        if not markdown:
            return
        snippet = self._extract_kindle_article_snippet(markdown)
        if snippet:
            self._json_store.update_json_dict(self._snippets_path, title, snippet)

    def save_bear_note_id_for_kindle_title(
        self, *, title: str, note_id: BearNoteId
    ) -> None:
        """Associate one Kindle article title with its typed Bear note ID."""
        self._json_store.update_json_dict(self._bear_map_path, title, note_id)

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
