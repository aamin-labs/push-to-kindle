import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import poll_gmail_to_kindle
import send_file_to_kindle
import send_to_kindle
from kindle_cli_environment import load_kindle_command_environment


class KindleCommandEnvironmentTests(unittest.TestCase):
    def test_loads_repo_dotenv_when_python_dotenv_is_available(self):
        dotenv_module = Mock()

        with patch.dict(sys.modules, {"dotenv": dotenv_module}):
            load_kindle_command_environment()

        dotenv_module.load_dotenv.assert_called_once_with(
            Path(__file__).parent / ".env"
        )


class KindleCommandFailureTests(unittest.TestCase):
    @staticmethod
    def run_failing_command(main, argv):
        stderr = io.StringIO()
        with patch.object(sys, "argv", argv), contextlib.redirect_stderr(stderr):
            with unittest.TestCase().assertRaises(SystemExit) as raised:
                main()
        return raised.exception.code, stderr.getvalue()

    @patch("send_to_kindle.load_kindle_delivery_service")
    def test_article_command_has_searchable_failure_prefix(self, load_service):
        load_service.side_effect = RuntimeError("network unavailable")

        status, message = self.run_failing_command(
            send_to_kindle.main, ["send_to_kindle.py", "https://example.com/article"]
        )

        self.assertEqual(status, 1)
        self.assertEqual(
            message, "Kindle article delivery command failed: network unavailable\n"
        )

    @patch("send_file_to_kindle.load_kindle_delivery_service")
    def test_file_command_has_searchable_failure_prefix(self, load_service):
        load_service.side_effect = RuntimeError("SMTP unavailable")

        status, message = self.run_failing_command(
            send_file_to_kindle.main, ["send_file_to_kindle.py", "book.pdf"]
        )

        self.assertEqual(status, 1)
        self.assertEqual(
            message, "Kindle file delivery command failed: SMTP unavailable\n"
        )

    @patch("poll_gmail_to_kindle.load_gmail_to_kindle_poller")
    def test_gmail_command_has_searchable_failure_prefix(self, load_poller):
        load_poller.side_effect = RuntimeError("login rejected")

        status, message = self.run_failing_command(
            poll_gmail_to_kindle.main, ["poll_gmail_to_kindle.py"]
        )

        self.assertEqual(status, 1)
        self.assertEqual(
            message, "Gmail to Kindle polling command failed: login rejected\n"
        )

    @patch("send_to_kindle.load_kindle_delivery_service")
    def test_article_command_rejects_retired_bear_flag_before_delivery(
        self, load_service
    ):
        status, message = self.run_failing_command(
            send_to_kindle.main,
            ["send_to_kindle.py", "https://example.com/article", "--save-to-bear"],
        )

        self.assertEqual(status, 2)
        self.assertIn("unrecognized arguments: --save-to-bear", message)
        load_service.assert_not_called()


if __name__ == "__main__":
    unittest.main()
