import contextlib
import io
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from article_extraction import KindleEpubArticle, KindleHtmlArticle
from kindle_delivery import (
    KindleDeliveryService,
    KindlePreviewDelivery,
    KindleSentDelivery,
)
from kindle_html_rendering import render_kindle_html_document
from kindle_markdown_rendering import render_markdown_for_kindle
from sent_link_register import LinkAlreadySentError, SentLinkRegister


class FakeExtractor:
    def __init__(self):
        self.calls = []

    def prepare_url_for_kindle(self, url: str, *, include_images: bool = True):
        self.calls.append(("prepare_url_for_kindle", url, include_images))
        if url.startswith("https://x.com/"):
            return KindleEpubArticle(
                title="Thread",
                source_url=url,
                author="x.com",
                markdown_content="# Thread",
            )
        return KindleHtmlArticle(
            title="Example Article",
            source_url=url,
            author="Example Author",
            html_content="<p>Hello world</p>",
            markdown_content="Hello world",
        )

    def prepare_local_html_for_kindle(
        self, path: str, *, title_override: str | None = None
    ):
        self.calls.append(("prepare_local_html_for_kindle", path, title_override))
        return KindleHtmlArticle(
            title=title_override or "Local HTML",
            source_url="",
            html_content="<p>Local</p>",
        )


class FakeSmtpSender:
    def __init__(self):
        self.sent = []

    def send_kindle_attachment(
        self,
        *,
        title,
        attachment_bytes,
        mime_type,
        extension,
        filename=None,
    ):
        self.sent.append((title, attachment_bytes, mime_type, extension, filename))


class SentLinkDeliveryTests(unittest.TestCase):
    URL = "https://example.com/article"

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "sent-links.json"
        self.register = SentLinkRegister(self.path)
        self.extractor = FakeExtractor()
        self.smtp = FakeSmtpSender()
        self.service = KindleDeliveryService(
            self.extractor, self.smtp, sent_link_register=self.register
        )

    def test_repeat_is_stopped_before_fetching_unless_resent(self):
        self.service.deliver_url_to_kindle(self.URL)
        with self.assertRaisesRegex(
            LinkAlreadySentError, r"^Already sent on \d+ \w+ \d{4}: Example Article$"
        ):
            self.service.deliver_url_to_kindle(self.URL + "?utm_source=mail")
        self.assertEqual(1, len(self.extractor.calls))
        self.service.deliver_url_to_kindle(self.URL, resend=True)
        self.assertEqual(2, len(self.smtp.sent))

    def test_failed_send_and_dry_run_are_not_recorded(self):
        self.service.deliver_url_to_kindle(
            self.URL, dry_run=True, preview_directory=self.root
        )
        with patch.object(
            self.smtp, "send_kindle_attachment", side_effect=RuntimeError("down")
        ):
            with self.assertRaisesRegex(RuntimeError, "down"):
                self.service.deliver_url_to_kindle(self.URL)
        self.assertFalse(self.path.exists())

    def test_damaged_register_stops_before_sending(self):
        self.path.write_text("{broken", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "damaged"):
            self.service.deliver_url_to_kindle(self.URL)
        self.assertEqual([], self.smtp.sent)

    def test_recording_failure_does_not_report_a_failed_send(self):
        with patch.object(
            self.register, "record_sent_link", side_effect=OSError("disk full")
        ):
            with contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.service.deliver_url_to_kindle(self.URL)
        self.assertEqual(1, len(self.smtp.sent))
        self.assertIn("not recorded: disk full", stderr.getvalue())


class KindleDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.cwd = os.getcwd()
        os.chdir(self.tmpdir.name)
        self.addCleanup(lambda: os.chdir(self.cwd))

        self.extractor = FakeExtractor()
        self.smtp = FakeSmtpSender()
        self.service = KindleDeliveryService(
            extractor=self.extractor,
            smtp_sender=self.smtp,
            epub_converter=lambda title, markdown, author="": b"epub-bytes",
        )

    def test_deliver_url_sends_html(self):
        result = self.service.deliver_url_to_kindle(
            "https://example.com/article",
            include_images=False,
            dry_run=False,
        )

        self.assertIsInstance(result, KindleSentDelivery)
        self.assertEqual("html", result.kindle_format)
        self.assertEqual(
            [("prepare_url_for_kindle", "https://example.com/article", False)],
            self.extractor.calls,
        )
        self.assertEqual(1, len(self.smtp.sent))
        self.assertEqual("Example Article", self.smtp.sent[0][0])
        self.assertIn(
            b'<meta name="author" content="Example Author">', self.smtp.sent[0][1]
        )
        self.assertEqual(("text", "html"), self.smtp.sent[0][2])

    def test_successful_url_delivery_creates_no_local_state(self):
        with tempfile.TemporaryDirectory() as home:
            with patch.dict(os.environ, {"HOME": home}):
                service = KindleDeliveryService(
                    extractor=self.extractor,
                    smtp_sender=self.smtp,
                    epub_converter=lambda title, markdown, author="": b"epub-bytes",
                )
                for url in (
                    "https://example.com/article",
                    "https://x.com/example/status/1",
                ):
                    with self.subTest(url=url):
                        result = service.deliver_url_to_kindle(url)
                        self.assertIsInstance(result, KindleSentDelivery)
                        self.assertEqual([], list(Path.cwd().iterdir()))
                        self.assertEqual([], list(Path(home).iterdir()))
        self.assertEqual(2, len(self.smtp.sent))

    def test_deliver_url_sends_extracted_epub(self):
        result = self.service.deliver_url_to_kindle(
            "https://x.com/example/status/1", dry_run=False
        )

        self.assertIsInstance(result, KindleSentDelivery)
        self.assertEqual("epub", result.kindle_format)
        self.assertEqual(
            [("prepare_url_for_kindle", "https://x.com/example/status/1", True)],
            self.extractor.calls,
        )
        self.assertEqual(("application", "epub+zip"), self.smtp.sent[0][2])

    def test_dry_run_writes_preview_without_side_effects(self):
        result = self.service.deliver_html_file_to_kindle(
            "article.html", title_override="Preview", dry_run=True
        )

        self.assertIsInstance(result, KindlePreviewDelivery)
        self.assertEqual("html", result.preview_format)
        self.assertTrue(result.preview_path.name.endswith("Preview.html"))
        self.assertTrue(result.preview_path.exists())
        self.assertEqual([], self.smtp.sent)
        again = self.service.deliver_html_file_to_kindle(
            "article.html", title_override="Preview", dry_run=True
        )
        self.assertNotEqual(result.preview_path, again.preview_path)
        self.assertEqual(Path.cwd(), result.preview_path.parent.parent)
        self.assertIn("<p>Local</p>", result.preview_path.read_text(encoding="utf-8"))

    def test_concurrent_previews_preserve_existing_files_and_each_other(self):
        output_directory = Path(self.tmpdir.name) / "previews"
        output_directory.mkdir()
        existing = output_directory / "Preview.html"
        existing.write_text("keep me", encoding="utf-8")

        def preview(_):
            return self.service.deliver_html_file_to_kindle(
                "article.html",
                title_override="Preview",
                dry_run=True,
                preview_directory=output_directory,
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(preview, range(4)))

        paths = [result.preview_path for result in results]
        self.assertEqual(4, len(set(paths)))
        self.assertEqual(4, len({path.parent for path in paths}))
        for path in paths:
            self.assertEqual(output_directory.resolve(), path.parent.parent)
            self.assertIn("<p>Local</p>", path.read_text(encoding="utf-8"))
        self.assertEqual("keep me", existing.read_text(encoding="utf-8"))
        self.assertEqual([], self.smtp.sent)

    def test_epub_preview_uses_requested_directory_without_conversion(self):
        with patch.object(self.service, "_epub_converter") as converter:
            result = self.service.deliver_url_to_kindle(
                "https://x.com/example/status/1",
                dry_run=True,
                preview_directory=Path(self.tmpdir.name) / "previews",
            )
        self.assertEqual("markdown", result.preview_format)
        self.assertEqual("# Thread", result.preview_path.read_text(encoding="utf-8"))
        self.assertEqual("previews", result.preview_path.parent.parent.name)
        converter.assert_not_called()
        self.assertEqual([], self.smtp.sent)

    def test_deliver_file_sends_exact_bytes_and_preserves_filename(self):
        file_path = Path(self.tmpdir.name) / "Kindle Draft.pdf"
        file_path.write_bytes(b"%PDF-1.4 bytes")

        result = self.service.deliver_file_to_kindle(str(file_path))

        self.assertIsInstance(result, KindleSentDelivery)
        self.assertEqual("file", result.kindle_format)
        self.assertEqual("Kindle Draft", result.title)
        self.assertEqual(file_path.resolve(), result.source_path)
        self.assertEqual([], self.extractor.calls)
        self.assertEqual(1, len(self.smtp.sent))
        self.assertEqual(
            (
                "Kindle Draft",
                b"%PDF-1.4 bytes",
                ("application", "pdf"),
                "pdf",
                "Kindle Draft.pdf",
            ),
            self.smtp.sent[0],
        )

    def test_deliver_file_falls_back_to_octet_stream_for_unknown_extension(self):
        file_path = Path(self.tmpdir.name) / "notes.unknownkindle"
        file_path.write_bytes(b"raw")

        self.service.deliver_file_to_kindle(str(file_path))

        self.assertEqual(("application", "octet-stream"), self.smtp.sent[0][2])
        self.assertEqual("unknownkindle", self.smtp.sent[0][3])

    def test_deliver_file_sends_markdown_as_html_attachment(self):
        file_path = Path(self.tmpdir.name) / "Notes.md"
        file_path.write_bytes(b"# Heading\n\n- item\n")

        result = self.service.deliver_file_to_kindle(str(file_path))

        self.assertIsInstance(result, KindleSentDelivery)
        self.assertEqual("file", result.kindle_format)
        self.assertEqual("Notes", result.title)
        title, payload, mime_type, extension, filename = self.smtp.sent[0]
        self.assertEqual("Notes", title)
        self.assertEqual(("text", "html"), mime_type)
        self.assertEqual("html", extension)
        self.assertEqual("Notes.html", filename)
        self.assertIn(b"<h1>Heading</h1>", payload)
        self.assertIn(b"<ul><li>item</li></ul>", payload)

    def test_deliver_file_sends_markdown_extension_case_insensitively_as_html(self):
        file_path = Path(self.tmpdir.name) / "Draft.MARKDOWN"
        file_path.write_bytes(b"draft body")

        self.service.deliver_file_to_kindle(str(file_path))

        self.assertEqual(("text", "html"), self.smtp.sent[0][2])
        self.assertEqual("html", self.smtp.sent[0][3])
        self.assertEqual("Draft.html", self.smtp.sent[0][4])
        self.assertIn(b"<p>draft body</p>", self.smtp.sent[0][1])

    def test_deliver_file_preserves_markdown_syntax_inside_inline_code(self):
        file_path = Path(self.tmpdir.name) / "Code Notes.md"
        file_path.write_text("Use `**kwargs**` and `[x](y)`.\n", encoding="utf-8")

        self.service.deliver_file_to_kindle(str(file_path))

        payload = self.smtp.sent[0][1]
        self.assertIn(b"<code>**kwargs**</code>", payload)
        self.assertIn(b"<code>[x](y)</code>", payload)
        self.assertNotIn(b"<code><strong>kwargs</strong></code>", payload)
        self.assertNotIn(b'<code><a href="y">x</a></code>', payload)

    def test_deliver_file_dry_run_validates_without_sending(self):
        file_path = Path(self.tmpdir.name) / "book.epub"
        file_path.write_bytes(b"epub")

        result = self.service.deliver_file_to_kindle(str(file_path), dry_run=True)

        self.assertIsInstance(result, KindlePreviewDelivery)
        self.assertEqual("file", result.preview_format)
        self.assertEqual(file_path.resolve(), result.preview_path)
        self.assertEqual([], self.smtp.sent)

    def test_rendering_apis_have_kindle_specific_keyword_arguments(self):
        content_html = render_markdown_for_kindle(markdown_text="# Heading")
        document = render_kindle_html_document(
            title="Title", content_html=content_html, author="Author"
        )

        self.assertIn("<h1>Heading</h1>", document)
        self.assertIn('<meta name="author" content="Author">', document)

    def test_deliver_file_rejects_missing_path(self):
        with self.assertRaises(FileNotFoundError):
            self.service.deliver_file_to_kindle(
                str(Path(self.tmpdir.name) / "missing.pdf")
            )

    def test_deliver_file_rejects_directory_path(self):
        with self.assertRaises(ValueError):
            self.service.deliver_file_to_kindle(self.tmpdir.name)


if __name__ == "__main__":
    unittest.main()
