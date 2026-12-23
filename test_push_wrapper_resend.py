import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

URL = "https://example.com/a?id=1&b=2"
FAKE_PYTHON = """#!/bin/bash
[[ "$1" == *active_browser_url.py ]] && exit 0
echo "SEND ${*:2}" >> "$CALLS"
[[ -n "$FAIL" ]] && { echo "broken"; exit 1; }
[[ "$2" == "--resend" ]] && { echo "Sent to Kindle: Title"; exit 0; }
echo "Already sent on 12 Dec 2026: Title"
exit 3
"""
FAKE_OSASCRIPT = """#!/bin/bash
echo "ALERT $*" >> "$CALLS"
script=$(cat)
echo "$script" >> "$CALLS"
[[ "$script" == *"Send Again"* ]] && exit "$CANCELLED"
exit 0
"""


class PushWrapperResendTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.project = self.home / "dev/projects/push-to-kindle"
        self.calls = self.home / "calls"
        self.write_command(self.project / ".venv/bin/python3", FAKE_PYTHON)
        self.write_command(self.home / "bin/osascript", FAKE_OSASCRIPT)
        self.write_command(self.home / "bin/pbpaste", f"#!/bin/bash\necho '{URL}'\n")

    @staticmethod
    def write_command(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o755)

    def run_wrapper(self, name, *args, cancelled="0", fail=""):
        self.calls.write_text("")
        wrapper = self.project / name
        shutil.copyfile(Path(__file__).with_name(name), wrapper)
        result = subprocess.run(
            ["/bin/bash", str(wrapper), *args],
            env=dict(
                os.environ,
                HOME=str(self.home),
                PATH=f"{self.home}/bin:/usr/bin:/bin",
                CALLS=str(self.calls),
                CANCELLED=cancelled,
                FAIL=fail,
            ),
            capture_output=True,
            text=True,
            timeout=15,
        )
        calls = self.calls.read_text()
        sends = [line for line in calls.splitlines() if line.startswith("SEND")]
        return result, sends, calls

    def test_alfred_resends_after_confirmation(self):
        result, sends, calls = self.run_wrapper("alfred_push_to_kindle.sh")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([f"SEND {URL}", f"SEND --resend {URL}"], sends)
        self.assertIn("ALERT - Already sent on 12 Dec 2026: Title", calls)
        self.assertIn("Push to Kindle Complete", calls)

    def test_alfred_cancel_sends_nothing_more(self):
        result, sends, calls = self.run_wrapper(
            "alfred_push_to_kindle.sh", cancelled="1"
        )
        self.assertEqual(0, result.returncode)
        self.assertEqual([f"SEND {URL}"], sends)
        self.assertNotIn("Push to Kindle Complete", calls)
        self.assertNotIn("Push to Kindle Failed", calls)

    def test_iphone_reports_duplicate_then_accepts_resend(self):
        result, sends, _ = self.run_wrapper("iphone_push_to_kindle.sh", URL)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("Already sent on 12 Dec 2026: Title\n", result.stdout)
        self.assertEqual([f"SEND {URL}"], sends)

        result, sends, _ = self.run_wrapper("iphone_push_to_kindle.sh", URL, "--resend")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([f"SEND --resend {URL}"], sends)

    def test_real_failures_still_fail(self):
        for name, args in (
            ("alfred_push_to_kindle.sh", ()),
            ("iphone_push_to_kindle.sh", (URL,)),
        ):
            with self.subTest(wrapper=name):
                result, sends, _ = self.run_wrapper(name, *args, fail="1")
                self.assertEqual(1, result.returncode)
                self.assertEqual(1, len(sends))


if __name__ == "__main__":
    unittest.main()
