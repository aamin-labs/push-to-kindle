import contextlib
import io
import os
import subprocess
import tempfile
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


class KindleCommandPreviewTests(unittest.TestCase):
    def test_real_html_cli_preserves_separate_previews_without_credentials(self):
        repository = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "input.html"
            source.write_text("<p>Offline preview check</p>", encoding="utf-8")
            output = root / "preview output"
            environment = dict(
                os.environ,
                KINDLE_EMAIL="",
                SMTP_SERVER="",
                SMTP_USER="",
                SMTP_PASSWORD="",
                SMTP_PORT="587",
            )
            command = [
                sys.executable,
                str(repository / "send_to_kindle.py"),
                "--html-file",
                str(source),
                "--title",
                "CLI preview",
                "--dry-run",
                "--output-dir",
                str(output),
            ]
            for _ in range(2):
                result = subprocess.run(
                    command,
                    cwd=root,
                    env=environment,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertIn("Dry run", result.stdout)
            previews = list(output.glob("*/CLI preview.html"))
            self.assertEqual(2, len(previews))
            for path in previews:
                self.assertIn("Offline preview check", path.read_text(encoding="utf-8"))
            self.assertEqual(
                "<p>Offline preview check</p>", source.read_text(encoding="utf-8")
            )


class KindleCommandFailureTests(unittest.TestCase):
    @staticmethod
    def run_failing_command(main, argv):
        stderr = io.StringIO()
        with patch.object(sys, "argv", argv), contextlib.redirect_stderr(stderr):
            with unittest.TestCase().assertRaises(SystemExit) as raised:
                main()
        return raised.exception.code, stderr.getvalue()

    def test_output_directory_requires_dry_run_before_loading_services(self):
        for module, factory, arguments in (
            (
                send_to_kindle,
                "load_kindle_delivery_service",
                ["https://example.com/article"],
            ),
            (poll_gmail_to_kindle, "load_gmail_to_kindle_poller", []),
        ):
            with (
                self.subTest(command=module.__name__),
                patch.object(module, factory) as load,
            ):
                status, message = self.run_failing_command(
                    module.main,
                    [module.__name__, *arguments, "--output-dir", "/tmp/previews"],
                )
                self.assertEqual(2, status)
                self.assertIn("--output-dir requires --dry-run", message)
                load.assert_not_called()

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
