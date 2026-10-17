"""Isolated, persistent output for Kindle preview runs."""

from pathlib import Path
import tempfile

from kindle_filename import sanitize_kindle_filename


class KindlePreviewWriter:
    """Keep one run's previews together without overwriting existing files."""

    def __init__(self, parent_directory: Path | None = None) -> None:
        if parent_directory is not None:
            parent_directory = parent_directory.expanduser().resolve()
            parent_directory.mkdir(parents=True, exist_ok=True)
        self.directory = Path(
            tempfile.mkdtemp(prefix="kindle-preview-", dir=parent_directory)
        ).resolve()

    def write_kindle_preview(self, title: str, content: str, extension: str) -> Path:
        """Write a uniquely named preview, preserving equal-title documents."""
        stem = sanitize_kindle_filename(title)
        number = 1
        while True:
            suffix = "" if number == 1 else f"-{number}"
            path = self.directory / f"{stem}{suffix}.{extension}"
            try:
                with path.open("x", encoding="utf-8") as preview:
                    preview.write(content)
                return path
            except FileExistsError:
                number += 1
