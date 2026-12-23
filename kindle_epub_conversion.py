"""Pandoc-backed conversion of article Markdown into Kindle EPUB bytes."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

_MEDIA_LINKS_FILTER = Path(__file__).with_name("kindle_epub_media_links.lua")


def convert_markdown_to_kindle_epub(
    title: str, markdown: str, *, author: str = ""
) -> bytes:
    """Convert Markdown to EPUB3 bytes; title and author become EPUB metadata.

    Embedded video and audio become links; images stay embedded.
    """
    try:
        subprocess.run(["pandoc", "--version"], capture_output=True, check=True)
    except FileNotFoundError as exc:
        raise RuntimeError(
            "Kindle EPUB conversion failed: pandoc is not installed; run brew install pandoc"
        ) from exc

    markdown_path = None
    epub_path = None
    try:
        with tempfile.NamedTemporaryFile(
            suffix=".md", delete=False, mode="w", encoding="utf-8"
        ) as markdown_file:
            markdown_file.write(markdown)
            markdown_path = markdown_file.name
        with tempfile.NamedTemporaryFile(suffix=".epub", delete=False) as epub_file:
            epub_path = epub_file.name

        command = [
            "pandoc",
            "--from",
            "markdown",
            "--to",
            "epub3",
            "-o",
            epub_path,
            "--lua-filter",
            str(_MEDIA_LINKS_FILTER),
            "--metadata",
            f"title={title}",
        ]
        if author:
            command.extend(["--metadata", f"author={author}"])
        command.append(markdown_path)
        result = subprocess.run(command, capture_output=True)
        if result.returncode != 0:
            error = result.stderr.decode().strip()
            raise RuntimeError(
                f"Kindle EPUB conversion failed: pandoc returned {error}"
            )

        return Path(epub_path).read_bytes()
    finally:
        if markdown_path:
            Path(markdown_path).unlink(missing_ok=True)
        if epub_path:
            Path(epub_path).unlink(missing_ok=True)
