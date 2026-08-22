"""Persistence adapter for small JSON dictionaries stored on disk."""

from __future__ import annotations

import json
from pathlib import Path

JsonDict = dict[str, object]


class JsonDictStore:
    """Load and save UTF-8 JSON objects, treating missing or invalid files as empty."""

    def load_json_dict(self, path: Path) -> JsonDict:
        """Return the JSON object at path, or an empty object when it cannot be read."""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {}

    def save_json_dict(self, path: Path, data: JsonDict) -> None:
        """Write data as indented UTF-8 JSON at path."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def update_json_dict(self, path: Path, key: str, value: object) -> None:
        """Set one key in the JSON object at path while preserving its other keys."""
        data = self.load_json_dict(path)
        data[key] = value
        self.save_json_dict(path, data)
