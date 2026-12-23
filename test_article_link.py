import unittest

from article_link import defuddle_url_for
from sent_link_register import normalize_link


class ArticleLinkTests(unittest.TestCase):
    def test_every_form_of_an_x_link_uses_defuddle_and_matches_as_one_link(self):
        post = "x.com/me/status/1"
        for url in (
            "https://x.com/me/status/1?s=20",
            "https://www.x.com/me/status/1",
            "https://twitter.com/me/status/1",
            "https://www.twitter.com/me/status/1?t=ab",
            "https://defuddle.md/x.com/me/status/1",
            "x.com/me/status/1",
        ):
            with self.subTest(url=url):
                self.assertEqual(f"https://defuddle.md/{post}", defuddle_url_for(url))
                self.assertEqual(post, normalize_link(url))

    def test_defuddle_links_are_unchanged_and_other_links_are_not_routed(self):
        wrapped = "https://defuddle.md/example.com/a?id=1"
        self.assertEqual(wrapped, defuddle_url_for(wrapped))
        for url in ("https://example.com/x.com/a", "https://notx.com/a"):
            with self.subTest(url=url):
                self.assertIsNone(defuddle_url_for(url))


if __name__ == "__main__":
    unittest.main()
