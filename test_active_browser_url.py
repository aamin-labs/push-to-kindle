import json
import unittest
from unittest import mock

import active_browser_url as abu

ARDIA_WINDOWS = json.dumps(
    [
        {
            "focused": False,
            "tabs": [{"url": "https://other-window.example/", "active": True}],
        },
        {
            "focused": True,
            "tabs": [
                {"url": "https://background-tab.example/", "active": False},
                {
                    "url": "https://review.firstround.com/dane-knecht-cloudflare/",
                    "active": True,
                },
            ],
        },
    ]
)


def fake_runner(frontmost, ardia_json="[]", brave_url="https://monkeytype.com/"):
    def run(command):
        if command[0] == "osascript" and abu.FRONTMOST_APP_SCRIPT in command:
            return frontmost
        if command[0] == "osascript" and abu.BRAVE_URL_SCRIPT in command:
            return brave_url
        if command[-2:] == ["windows", "--json"]:
            return ardia_json
        return ""

    return run


class ActiveBrowserUrlTests(unittest.TestCase):
    def setUp(self):
        which = mock.patch.object(abu.shutil, "which", return_value="/bin/ardia")
        which.start()
        self.addCleanup(which.stop)

    def test_ardia_in_front_returns_its_focused_active_tab_not_brave(self):
        runner = fake_runner("Ardia", ARDIA_WINDOWS)
        self.assertEqual(
            "https://review.firstround.com/dane-knecht-cloudflare/",
            abu.active_browser_url(runner),
        )

    def test_brave_in_front_returns_brave_url(self):
        runner = fake_runner("Brave Browser")
        self.assertEqual("https://monkeytype.com/", abu.active_browser_url(runner))

    def test_other_app_in_front_returns_nothing_so_wrapper_uses_clipboard(self):
        self.assertEqual("", abu.active_browser_url(fake_runner("Terminal")))

    def test_brave_missing_value_returns_nothing(self):
        runner = fake_runner("Brave Browser", brave_url="missing value")
        self.assertEqual("", abu.active_browser_url(runner))

    def test_ardia_with_no_focused_window_or_bad_json_returns_nothing(self):
        self.assertEqual("", abu.active_browser_url(fake_runner("Ardia", "[]")))
        self.assertEqual("", abu.active_browser_url(fake_runner("Ardia", "not json")))

    def test_ardia_cli_not_found_returns_nothing(self):
        with mock.patch.object(abu.shutil, "which", return_value=None):
            self.assertEqual(
                "", abu.active_browser_url(fake_runner("Ardia", ARDIA_WINDOWS))
            )


if __name__ == "__main__":
    unittest.main()
