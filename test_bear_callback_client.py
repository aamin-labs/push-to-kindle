import unittest

from bear_callback_client import render_bear_callback_html


class BearCallbackHtmlTests(unittest.TestCase):
    def test_callback_page_tries_to_close_tab(self):
        html = render_bear_callback_html()
        self.assertIn("window.close()", html)
        self.assertIn('location.replace("about:blank")', html)
        self.assertIn("Bear callback complete.", html)


if __name__ == "__main__":
    unittest.main()
