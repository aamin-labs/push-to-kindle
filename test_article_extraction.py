import contextlib
import io
import unittest
from unittest import mock

import requests
import trafilatura

from article_extraction import KindleArticleExtractor, KindleEpubArticle

PAGE_URL = "https://www.example.com/article"
PROSE = (
    "This Café article section contains enough supporting detail to look like a real "
    "blog post, with explanatory context and several complete sentences. "
) * 4
IMAGE = '<img src="/photo.png?w=1&amp;h=2" alt="A &quot;fine&quot; diagram">'
IMAGE_URL = "https://www.example.com/photo.png?w=1&h=2"
EMBEDDED = 'src="data:image/png;base64,aW1hZ2UtYnl0ZXM="'


def _page(body, head='<meta charset="utf-8">'):
    return (
        f"<html><head>{head}<title>Example</title></head>"
        f"<body><article>{body}</article></body></html>"
    )


def _response(content, content_type, status=200):
    response = requests.Response()
    response.status_code = status
    response._content = content
    response.headers["Content-Type"] = content_type
    response.encoding = requests.utils.get_encoding_from_headers(response.headers)
    return response


class ArticleExtractionTests(unittest.TestCase):
    """Run real extraction over page fixtures, replacing only HTTP."""

    def extract(
        self,
        page,
        *,
        url=PAGE_URL,
        content_type="text/html",
        image_type="image/png",
        include_images=True,
    ):
        content = page if isinstance(page, bytes) else page.encode("utf-8")
        self.requested = []

        def get(requested_url, **_):
            self.requested.append(requested_url)
            if "photo" in requested_url:
                return _response(b"image-bytes", image_type)
            return _response(content, content_type)

        with (
            mock.patch.object(requests, "get", get),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            return KindleArticleExtractor().prepare_url_for_kindle(
                url, include_images=include_images
            )

    def test_page_encoding_is_respected(self):
        body = f"<p>{PROSE}</p><p>{PROSE}</p>"
        latin_head = (
            '<meta http-equiv="Content-Type" content="text/html; charset=iso-8859-1">'
        )
        for name, page, content_type in (
            ("declared in page", _page(body).encode(), "text/html"),
            ("not declared", _page(body, head="").encode(), "text/html"),
            ("latin page", _page(body, head=latin_head).encode("latin-1"), "text/html"),
            (
                "header wins",
                _page(body).encode("latin-1"),
                "text/html; charset=iso-8859-1",
            ),
        ):
            with self.subTest(name):
                article = self.extract(page, content_type=content_type)
                self.assertIn("This Café article", article.html_content)

    def test_images_are_embedded_from_their_real_urls(self):
        article = self.extract(_page(f"<p>{PROSE}</p>{IMAGE}<p>{PROSE}</p>"))
        self.assertEqual([PAGE_URL, IMAGE_URL], self.requested)
        self.assertEqual(1, article.html_content.count("<img"))
        self.assertIn(EMBEDDED, article.html_content)

    def test_preserved_content_keeps_lists_and_embeds_images(self):
        # Trafilatura is made to lose the structure that the page itself has.
        page = _page(
            f"<p>{PROSE}</p><ul><li>First point</li></ul><figure>{IMAGE}</figure>"
            f"<p>{PROSE}</p>"
        )

        def extract(*_, output_format, **__):
            return "" if output_format == "xml" else f"<p>{PROSE}</p>"

        with mock.patch.object(trafilatura, "extract", extract):
            article = self.extract(page)
            self.assertEqual([PAGE_URL, IMAGE_URL], self.requested)
            without_images = self.extract(page, include_images=False)

        self.assertIn("<li>First point</li>", article.html_content)
        self.assertIn(
            f'{EMBEDDED} alt="A &quot;fine&quot; diagram"', article.html_content
        )
        self.assertIn("<li>First point</li>", without_images.html_content)
        self.assertNotIn("<img", without_images.html_content)
        self.assertNotIn("<figure>", without_images.html_content)

    def test_images_are_prepended_when_their_positions_are_unknown(self):
        # The article is too short for its own markup to be preferred.
        page = _page(f"<p>Short</p>{IMAGE}{IMAGE}")

        def extract(*_, output_format, **__):
            return "" if output_format == "xml" else "<p>Short</p>"

        with mock.patch.object(trafilatura, "extract", extract):
            article = self.extract(page)
            self.assertEqual([PAGE_URL, IMAGE_URL], self.requested)
            unusable = self.extract(page, image_type="image/webp")

        self.assertEqual(
            f'<figure><img {EMBEDDED} alt=""/></figure>\n<p>Short</p>',
            article.html_content,
        )
        self.assertEqual("<p>Short</p>", unusable.html_content)

    def test_images_that_cannot_be_embedded_stay_remote(self):
        article = self.extract(
            _page(f"<p>{PROSE}</p>{IMAGE}<p>{PROSE}</p>"), image_type="image/webp"
        )
        self.assertIn("photo.png?w=1&amp;h=2", article.html_content)

    def test_no_images_neither_downloads_nor_keeps_images(self):
        article = self.extract(
            _page(f"<p>{PROSE}</p>{IMAGE}<p>{PROSE}</p>"), include_images=False
        )
        self.assertEqual([PAGE_URL], self.requested)
        self.assertIn("This Café article", article.html_content)
        self.assertNotIn("<img", article.html_content)

    def test_failed_page_request_is_reported(self):
        response = _response(_page(f"<p>{PROSE}</p>").encode(), "text/html", 404)
        with mock.patch.object(requests, "get", return_value=response):
            with self.assertRaisesRegex(requests.HTTPError, "404"):
                KindleArticleExtractor().prepare_url_for_kindle(PAGE_URL)

    def test_title_prefers_article_metadata_over_page_title(self):
        head = '<meta property="og:title" content="Real title">'
        article = self.extract(_page(f"<p>{PROSE}</p>", head=head))
        self.assertEqual("Real title", article.title)

    def test_author_comes_from_metadata_or_source_domain(self):
        body = f"<p>{PROSE}</p><p>{PROSE}</p>"
        for head, expected in (
            ('<meta name="author" content="Jane Writer">', "Jane Writer"),
            ("", "example.com"),
        ):
            with self.subTest(expected):
                self.assertEqual(expected, self.extract(_page(body, head=head)).author)

    def test_x_links_are_fetched_from_defuddle_as_epub_articles(self):
        markdown = '---\ntitle: "Thread"\nauthor: "@example"\n---\n# Thread'
        for host in ("x.com", "twitter.com"):
            with self.subTest(host):
                article = self.extract(
                    markdown,
                    url=f"https://{host}/example/status/1",
                    content_type="text/markdown; charset=utf-8",
                )
                self.assertEqual(
                    ["https://defuddle.md/x.com/example/status/1"], self.requested
                )
                self.assertEqual(
                    KindleEpubArticle(
                        title="Thread", author="@example", markdown_content=markdown
                    ),
                    article,
                )

    def test_defuddle_failures_are_reported_with_their_cause(self):
        for body, content_type, status, expected in (
            (
                b'{"error": "Tweet deleted"}',
                "application/json",
                404,
                "defuddle.md error: Tweet deleted",
            ),
            (
                b'{"error": "Rate limited"}',
                "application/json",
                200,
                "defuddle.md error: Rate limited",
            ),
            (
                b'{"error": "Tweet unavailable"}',
                "text/markdown; charset=utf-8",
                200,
                "defuddle.md error: Tweet unavailable",
            ),
            (b"oops", "text/markdown", 500, "defuddle.md returned HTTP 500"),
            (
                b"<html></html>",
                "text/html",
                200,
                "defuddle.md returned unexpected content-type: text/html",
            ),
        ):
            response = _response(body, content_type, status)
            with (
                self.subTest(expected),
                mock.patch.object(requests, "get", return_value=response),
                self.assertRaises(ValueError) as raised,
            ):
                KindleArticleExtractor().prepare_url_for_kindle(
                    "https://x.com/example/status/1"
                )
            self.assertEqual(expected, str(raised.exception))


if __name__ == "__main__":
    unittest.main()
