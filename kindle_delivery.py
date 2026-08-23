"""Workflow for preparing and delivering articles to Kindle."""

from __future__ import annotations

import datetime
import mimetypes
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from article_extraction import KindleExtractedArticle
from bear_callback_client import BearCallbackClient, BearNoteId
from kindle_article_metadata import KindleArticleMetadataStore
from kindle_epub_conversion import convert_markdown_to_kindle_epub
from kindle_filename import sanitize_kindle_filename
from kindle_html_rendering import render_kindle_html_document
from kindle_markdown_rendering import render_markdown_for_kindle
from kindle_smtp_sender import KindleSmtpSender


@dataclass(frozen=True)
class KindleSentDelivery:
    """A completed Kindle send, including its attachment format and optional side effects."""

    title: str
    kindle_format: Literal["html", "epub", "file", "email"]
    source_path: Path | None = None
    bear_note_id: BearNoteId | None = None


@dataclass(frozen=True)
class KindlePreviewDelivery:
    """A dry-run Kindle delivery whose required preview path was written or validated."""

    title: str
    preview_format: Literal["html", "markdown", "file"]
    preview_path: Path


KindleDeliveryOutcome = KindleSentDelivery | KindlePreviewDelivery


@dataclass(frozen=True)
class _KindleFileAttachment:
    filename: str
    attachment_bytes: bytes
    mime_type: tuple[str, str]
    extension: str


class KindleDeliveryService:
    """Orchestrate extraction, rendering, metadata, Bear, and Kindle sending."""

    def __init__(
        self,
        extractor,
        smtp_sender: KindleSmtpSender,
        metadata_store: KindleArticleMetadataStore | None = None,
        bear_client: BearCallbackClient | None = None,
        *,
        platform: str | None = None,
        epub_converter=convert_markdown_to_kindle_epub,
    ):
        self._extractor = extractor
        self._smtp_sender = smtp_sender
        self._metadata_store = metadata_store or KindleArticleMetadataStore()
        self._bear_client = bear_client or BearCallbackClient()
        self._platform = platform or sys.platform
        self._epub_converter = epub_converter

    def deliver_url_to_kindle(
        self,
        url: str,
        *,
        include_images: bool = True,
        dry_run: bool = False,
        save_to_bear: bool = False,
    ) -> KindleDeliveryOutcome:
        """Extract and send a URL to Kindle, or write its dry-run preview."""
        print(f"Fetching: {url}")
        article = self._extractor.prepare_url_for_kindle(
            url, include_images=include_images
        )
        print(f"Extracted: {article.title!r}")
        return self._deliver(article, dry_run=dry_run, save_to_bear=save_to_bear)

    def deliver_html_file_to_kindle(
        self,
        path: str,
        *,
        title_override: str | None = None,
        dry_run: bool = False,
        save_to_bear: bool = False,
    ) -> KindleDeliveryOutcome:
        """Extract and send a local HTML file to Kindle, or write its preview."""
        print(f"Reading: {path}")
        article = self._extractor.prepare_local_html_for_kindle(
            path, title_override=title_override
        )
        return self._deliver(article, dry_run=dry_run, save_to_bear=save_to_bear)

    def deliver_file_to_kindle(
        self, path: str, *, dry_run: bool = False
    ) -> KindleDeliveryOutcome:
        """Send a local file to Kindle unchanged, except Markdown rendered as HTML."""
        file_path = Path(path).expanduser().resolve()
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        if not file_path.is_file():
            raise ValueError(f"Path is not a file: {file_path}")

        title = file_path.stem
        attachment = _prepare_file_attachment(file_path)
        if dry_run:
            print(f"Dry run — would send file to Kindle: {file_path}")
            return KindlePreviewDelivery(
                title=title, preview_format="file", preview_path=file_path
            )

        print(f"Sending file: {file_path}")
        self._smtp_sender.send_kindle_attachment(
            title=title,
            attachment_bytes=attachment.attachment_bytes,
            mime_type=attachment.mime_type,
            extension=attachment.extension,
            filename=attachment.filename,
        )
        print(f"Sent to Kindle: {attachment.filename}")
        return KindleSentDelivery(
            title=title, kindle_format="file", source_path=file_path
        )

    def _deliver(
        self, article: KindleExtractedArticle, *, dry_run: bool, save_to_bear: bool
    ) -> KindleDeliveryOutcome:
        if article.delivery_format == "epub":
            if dry_run:
                out_path = self._write_preview(
                    article.title, article.markdown_content, "md"
                )
                return KindlePreviewDelivery(
                    title=article.title,
                    preview_format="markdown",
                    preview_path=out_path,
                )

            print("Converting to EPUB...")
            payload = self._epub_converter(
                article.title, article.markdown_content, author=article.author
            )
            self._smtp_sender.send_kindle_attachment(
                title=article.title,
                attachment_bytes=payload,
                mime_type=("application", "epub+zip"),
                extension="epub",
            )
        else:
            html = render_kindle_html_document(
                title=article.title,
                content_html=article.html_content,
                author=article.author,
            )
            if dry_run:
                out_path = self._write_preview(article.title, html, "html")
                return KindlePreviewDelivery(
                    title=article.title,
                    preview_format="html",
                    preview_path=out_path,
                )

            self._smtp_sender.send_kindle_attachment(
                title=article.title,
                attachment_bytes=html.encode("utf-8"),
                mime_type=("text", "html"),
                extension="html",
            )

        note_id = None
        self._metadata_store.save_kindle_article_snippet(
            title=article.title, markdown=article.markdown_content
        )
        if save_to_bear and article.source_url and self._platform == "darwin":
            note_id = self._sync_bear_note(
                title=article.title,
                source_url=article.source_url,
                markdown=article.markdown_content,
            )
        print(f"Sent to Kindle: {article.title}")
        return KindleSentDelivery(
            title=article.title,
            kindle_format=article.delivery_format,
            bear_note_id=note_id,
        )

    def _sync_bear_note(
        self, *, title: str, source_url: str, markdown: str
    ) -> BearNoteId | None:
        today = datetime.date.today().isoformat()
        body_parts = [today, "", source_url]
        if markdown:
            body_parts += ["", "---", "", markdown]
        note_body = "\n".join(body_parts)
        try:
            result = self._bear_client.create_bear_note(
                title=title, text=note_body, tags="0a/reading"
            )
            raw_note_id = result.get("identifier") if result else None
            if raw_note_id:
                note_id = BearNoteId(raw_note_id)
                self._metadata_store.save_bear_note_id_for_kindle_title(
                    title=title, note_id=note_id
                )
                return note_id
            print("Warning: Bear note not created", file=sys.stderr)
            return None
        except Exception as exc:
            print(f"Warning: Bear note creation failed: {exc}", file=sys.stderr)
            return None

    @staticmethod
    def _write_preview(title: str, content: str, extension: str) -> Path:
        out_path = Path(f"{sanitize_kindle_filename(title)}.{extension}").resolve()
        out_path.write_text(content, encoding="utf-8")
        if extension == "html":
            print(f"Dry run — saved to: {out_path}")
            print("Open the file to preview how it will appear on Kindle.")
        else:
            print(f"Dry run — saved markdown to: {out_path}")
        return out_path


def _guess_mime_type(path: Path) -> tuple[str, str]:
    guessed_type, _ = mimetypes.guess_type(path.name)
    if not guessed_type:
        return ("application", "octet-stream")
    main_type, sub_type = guessed_type.split("/", 1)
    return (main_type, sub_type)


def _prepare_file_attachment(path: Path) -> _KindleFileAttachment:
    if path.suffix.lower() in {".md", ".markdown"}:
        content_html = render_markdown_for_kindle(
            markdown_text=path.read_text(encoding="utf-8")
        )
        html = render_kindle_html_document(title=path.stem, content_html=content_html)
        return _KindleFileAttachment(
            filename=f"{path.stem}.html",
            attachment_bytes=html.encode("utf-8"),
            mime_type=("text", "html"),
            extension="html",
        )
    return _KindleFileAttachment(
        filename=path.name,
        attachment_bytes=path.read_bytes(),
        mime_type=_guess_mime_type(path),
        extension=path.suffix.lstrip(".") or "bin",
    )


def load_kindle_delivery_service(extractor) -> KindleDeliveryService:
    """Build the Kindle delivery workflow from SMTP environment variables."""
    return KindleDeliveryService(
        extractor=extractor,
        smtp_sender=KindleSmtpSender(
            kindle_email=os.getenv("KINDLE_EMAIL", ""),
            smtp_server=os.getenv("SMTP_SERVER"),
            smtp_port=int(os.getenv("SMTP_PORT", "587")),
            smtp_user=os.getenv("SMTP_USER"),
            smtp_password=os.getenv("SMTP_PASSWORD"),
        ),
    )
