import json
import tempfile
import unittest
from pathlib import Path

from sent_link_register import SentLinkRegister, normalize_link


class NormalizeLinkTests(unittest.TestCase):
    def test_equivalent_links_match(self):
        for first, second in (
            ("https://example.com/a", "http://www.Example.com/a/#part"),
            ("https://example.com/a", " https://example.com/a?utm_source=x&fbclid=1\n"),
            ("https://example.com/a?id=1", "https://example.com/a?utm_medium=m&id=1"),
            ("https://x.com/me/status/1", "https://twitter.com/me/status/1?s=20&t=ab"),
            ("https://x.com/me/status/1", "https://defuddle.md/x.com/me/status/1"),
            ("https://example.com", "example.com/"),
        ):
            with self.subTest(second=second):
                self.assertEqual(normalize_link(first), normalize_link(second))

    def test_different_articles_stay_separate(self):
        for first, second in (
            ("https://example.com/a?id=1", "https://example.com/a?id=2"),
            ("https://example.com/a?s=1", "https://example.com/a?s=2"),
            ("https://example.com/a", "https://example.com/A"),
            ("https://example.com/a", "https://blog.example.com/a"),
        ):
            with self.subTest(second=second):
                self.assertNotEqual(normalize_link(first), normalize_link(second))


class SentLinkRegisterTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "nested" / "sent-links.json"
        self.register = SentLinkRegister(self.path)

    def test_resend_keeps_first_date_and_updates_latest(self):
        self.assertIsNone(self.register.find_sent_link("https://example.com/a"))
        self.register.record_sent_link("https://example.com/a", "Título")
        data = json.loads(self.path.read_text(encoding="utf-8"))
        old = "2026-01-02T03:04:05+04:00"
        data["example.com/a"].update(first_sent=old, last_sent=old)
        self.path.write_text(json.dumps(data), encoding="utf-8")

        self.register.record_sent_link("https://www.example.com/a/", "Título")

        link = self.register.find_sent_link("https://example.com/a")
        self.assertEqual(old, link.first_sent)
        self.assertGreater(link.last_sent, old)
        self.assertEqual("Título", link.title)
        self.assertEqual([self.path], list(self.path.parent.iterdir()))

    def test_damaged_register_is_rejected_and_preserved(self):
        self.path.parent.mkdir()
        for content in ("{broken", "[]", '{"example.com/a": "yes"}', ""):
            with self.subTest(content=content):
                self.path.write_text(content, encoding="utf-8")
                with self.assertRaisesRegex(RuntimeError, "damaged"):
                    self.register.record_sent_link("https://example.com/b", "B")
                self.assertEqual(content, self.path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
