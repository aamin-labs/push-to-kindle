"""Workflow for preparing and delivering articles to Kindle."""

from __future__ import annotations

import mimetypes
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from article_extraction import KindleEpubArticle, KindleExtractedArticle
from kindle_epub_conversion import convert_markdown_to_kindle_epub
from kindle_html_rendering import render_kindle_html_document
from kindle_markdown_rendering import render_markdown_for_kindle
from kindle_preview_output import KindlePreviewWriter
from kindle_smtp_sender import KindleSmtpSender
from sent_link_register import (
    LinkAlreadySentError,
    SentLinkRegister,
    load_sent_link_register,
)


@dataclass(frozen=True)
class KindleSentDelivery:
    """A completed Kindle send, including its attachment format and source path."""

    title: str
    kindle_format: Literal["html", "epub", "file"]
    source_path: Path | None = None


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
    """Orchestrate extraction, rendering, and Kindle sending."""

    def __init__(
        self,
        extractor,
        smtp_sender: KindleSmtpSender,
        *,
        epub_converter=convert_markdown_to_kindle_epub,
        sent_link_register: SentLinkRegister | None = None,
    ):
        self._extractor = extractor
        self._smtp_sender = smtp_sender
        self._epub_converter = epub_converter
        self._sent_link_register = sent_link_register

    def deliver_url_to_kindle(
        self,
        url: str,
        *,
        include_images: bool = True,
        dry_run: bool = False,
        preview_directory: Path | None = None,
        resend: bool = False,
    ) -> KindleDeliveryOutcome:
        """Extract and send a URL to Kindle, or write its dry-run preview.

        Raises LinkAlreadySentError before fetching a link that is in the register,
        unless resend is set. Dry runs neither check nor update the register.
        """
        register = None if dry_run else self._sent_link_register
        if register:
            sent_link = register.find_sent_link(url)
            if sent_link and not resend:
                raise LinkAlreadySentError(sent_link)

        print(f"Fetching: {url}")
        article = self._extractor.prepare_url_for_kindle(
            url, include_images=include_images
        )
        print(f"Extracted: {article.title!r}")
        outcome = self._deliver(
            article, dry_run=dry_run, preview_directory=preview_directory
        )
        if register:
            try:
                register.record_sent_link(url, article.title)
            except (OSError, RuntimeError) as exc:
                # The article is already sent; failing here would invite a repeat send.
                print(
                    f"Sent to Kindle, but the link was not recorded: {exc}",
                    file=sys.stderr,
                )
        return outcome

    def deliver_html_file_to_kindle(
        self,
        path: str,
        *,
        title_override: str | None = None,
        dry_run: bool = False,
        preview_directory: Path | None = None,
    ) -> KindleDeliveryOutcome:
        """Extract and send a local HTML file to Kindle, or write its preview."""
        print(f"Reading: {path}")
        article = self._extractor.prepare_local_html_for_kindle(
            path, title_override=title_override
        )
        return self._deliver(
            article, dry_run=dry_run, preview_directory=preview_directory
        )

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

    def deliver_html_document_to_kindle(
        self,
        title: str,
        html_document: str,
        *,
        preview_writer: KindlePreviewWriter | None = None,
    ) -> KindleDeliveryOutcome:
        """Send a complete HTML document, or only preview it when given a writer."""
        if preview_writer is not None:
            preview_path = preview_writer.write_kindle_preview(
                title, html_document, "html"
            )
            return KindlePreviewDelivery(
                title=title, preview_format="html", preview_path=preview_path
            )
        self._smtp_sender.send_kindle_attachment(
            title=title,
            attachment_bytes=html_document.encode("utf-8"),
            mime_type=("text", "html"),
            extension="html",
        )
        return KindleSentDelivery(title=title, kindle_format="html")

    def _deliver(
        self,
        article: KindleExtractedArticle,
        *,
        dry_run: bool,
        preview_directory: Path | None,
    ) -> KindleDeliveryOutcome:
        preview_writer = None
        if dry_run:
            preview_writer = KindlePreviewWriter(
                preview_directory if preview_directory is not None else Path.cwd()
            )

        if article.delivery_format == "epub":
            outcome = self._deliver_epub(article, preview_writer)
        else:
            html = render_kindle_html_document(
                title=article.title,
                content_html=article.html_content,
                author=article.author,
            )
            outcome = self.deliver_html_document_to_kindle(
                article.title, html, preview_writer=preview_writer
            )

        if isinstance(outcome, KindleSentDelivery):
            print(f"Sent to Kindle: {outcome.title}")
        elif outcome.preview_format == "html":
            print(f"Dry run — saved to: {outcome.preview_path}")
            print("Open the file to preview how it will appear on Kindle.")
        else:
            print(f"Dry run — saved markdown to: {outcome.preview_path}")
        return outcome

    def _deliver_epub(
        self, article: KindleEpubArticle, preview_writer: KindlePreviewWriter | None
    ) -> KindleDeliveryOutcome:
        if preview_writer is not None:
            preview_path = preview_writer.write_kindle_preview(
                article.title, article.markdown_content, "md"
            )
            return KindlePreviewDelivery(
                title=article.title,
                preview_format="markdown",
                preview_path=preview_path,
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
        return KindleSentDelivery(title=article.title, kindle_format="epub")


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


def load_kindle_delivery_service(extractor=None) -> KindleDeliveryService:
    """Build the delivery workflow from SMTP environment variables.

    Only URL and local HTML article delivery need an extractor.
    """
    return KindleDeliveryService(
        extractor=extractor,
        smtp_sender=KindleSmtpSender(
            kindle_email=os.getenv("KINDLE_EMAIL", ""),
            smtp_server=os.getenv("SMTP_SERVER"),
            smtp_port=int(os.getenv("SMTP_PORT", "587")),
            smtp_user=os.getenv("SMTP_USER"),
            smtp_password=os.getenv("SMTP_PASSWORD"),
        ),
        sent_link_register=load_sent_link_register(),
    )
