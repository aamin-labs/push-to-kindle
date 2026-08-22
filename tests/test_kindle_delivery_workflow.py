import os
import tempfile
import unittest
from pathlib import Path

from article_extraction import KindleEpubArticle, KindleHtmlArticle
from json_dict_store import JsonDictStore
from kindle_delivery import ArticleMetadataStore, KindleDeliveryService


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

    def send_attachment(
        self, title, attachment_bytes, mime_type, extension, *, filename=None
    ):
        self.sent.append((title, attachment_bytes, mime_type, extension, filename))


class FakeBearClient:
    def __init__(self):
        self.created = []

    def create_bear_note(self, *, title: str, text: str, tags: str):
        self.created.append((title, text, tags))
        return {"identifier": "note-123"}


class KindleDeliveryWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.cwd = os.getcwd()
        os.chdir(self.tmpdir.name)
        self.addCleanup(lambda: os.chdir(self.cwd))

        self.extractor = FakeExtractor()
        self.smtp = FakeSmtpSender()
        self.bear = FakeBearClient()
        self.metadata_store = ArticleMetadataStore(
            json_store=JsonDictStore(),
            snippets_path=Path(self.tmpdir.name) / "snippets.json",
            bear_map_path=Path(self.tmpdir.name) / "bear-map.json",
        )
        self.service = KindleDeliveryService(
            extractor=self.extractor,
            smtp_sender=self.smtp,
            metadata_store=self.metadata_store,
            bear_client=self.bear,
            platform="darwin",
            epub_converter=lambda title, markdown, author="": b"epub-bytes",
        )

    def test_deliver_url_updates_metadata_and_bear_note_when_opted_in(self):
        result = self.service.deliver_url(
            "https://example.com/article",
            include_images=False,
            dry_run=False,
            save_to_bear=True,
        )

        self.assertEqual("html", result.delivered_format)
        self.assertEqual("note-123", result.bear_note_id)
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
        self.assertEqual(1, len(self.bear.created))

    def test_deliver_url_skips_bear_note_by_default(self):
        result = self.service.deliver_url("https://example.com/article", dry_run=False)

        self.assertEqual("html", result.delivered_format)
        self.assertIsNone(result.bear_note_id)
        self.assertEqual([], self.bear.created)

    def test_x_url_uses_defuddle_path(self):
        result = self.service.deliver_url(
            "https://x.com/example/status/1", dry_run=False
        )

        self.assertEqual("epub", result.delivered_format)
        self.assertEqual(
            [("prepare_url_for_kindle", "https://x.com/example/status/1", True)],
            self.extractor.calls,
        )
        self.assertEqual(("application", "epub+zip"), self.smtp.sent[0][2])

    def test_dry_run_writes_preview_without_side_effects(self):
        result = self.service.deliver_html_file(
            "article.html", title_override="Preview", dry_run=True
        )

        self.assertEqual("dry-run", result.delivered_format)
        self.assertTrue(result.output_path.endswith("Preview.html"))
        self.assertTrue(Path(result.output_path).exists())
        self.assertEqual([], self.smtp.sent)
        self.assertEqual([], self.bear.created)

    def test_deliver_file_sends_exact_bytes_and_preserves_filename(self):
        file_path = Path(self.tmpdir.name) / "Kindle Draft.pdf"
        file_path.write_bytes(b"%PDF-1.4 bytes")

        result = self.service.deliver_file(str(file_path))

        self.assertEqual("file", result.delivered_format)
        self.assertEqual("Kindle Draft", result.title)
        self.assertEqual(str(file_path.resolve()), result.output_path)
        self.assertEqual([], self.extractor.calls)
        self.assertEqual([], self.bear.created)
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

        self.service.deliver_file(str(file_path))

        self.assertEqual(("application", "octet-stream"), self.smtp.sent[0][2])
        self.assertEqual("unknownkindle", self.smtp.sent[0][3])

    def test_deliver_file_sends_markdown_as_html_attachment(self):
        file_path = Path(self.tmpdir.name) / "Notes.md"
        file_path.write_bytes(b"# Heading\n\n- item\n")

        result = self.service.deliver_file(str(file_path))

        self.assertEqual("file", result.delivered_format)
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

        self.service.deliver_file(str(file_path))

        self.assertEqual(("text", "html"), self.smtp.sent[0][2])
        self.assertEqual("html", self.smtp.sent[0][3])
        self.assertEqual("Draft.html", self.smtp.sent[0][4])
        self.assertIn(b"<p>draft body</p>", self.smtp.sent[0][1])

    def test_deliver_file_preserves_markdown_syntax_inside_inline_code(self):
        file_path = Path(self.tmpdir.name) / "Code Notes.md"
        file_path.write_text("Use `**kwargs**` and `[x](y)`.\n", encoding="utf-8")

        self.service.deliver_file(str(file_path))

        payload = self.smtp.sent[0][1]
        self.assertIn(b"<code>**kwargs**</code>", payload)
        self.assertIn(b"<code>[x](y)</code>", payload)
        self.assertNotIn(b"<code><strong>kwargs</strong></code>", payload)
        self.assertNotIn(b'<code><a href="y">x</a></code>', payload)

    def test_deliver_file_dry_run_validates_without_sending(self):
        file_path = Path(self.tmpdir.name) / "book.epub"
        file_path.write_bytes(b"epub")

        result = self.service.deliver_file(str(file_path), dry_run=True)

        self.assertEqual("dry-run", result.delivered_format)
        self.assertEqual(str(file_path.resolve()), result.output_path)
        self.assertEqual([], self.smtp.sent)
        self.assertEqual([], self.bear.created)

    def test_deliver_file_rejects_missing_path(self):
        with self.assertRaises(FileNotFoundError):
            self.service.deliver_file(str(Path(self.tmpdir.name) / "missing.pdf"))

    def test_deliver_file_rejects_directory_path(self):
        with self.assertRaises(ValueError):
            self.service.deliver_file(self.tmpdir.name)


if __name__ == "__main__":
    unittest.main()
