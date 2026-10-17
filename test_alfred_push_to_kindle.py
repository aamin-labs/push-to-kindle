import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class AlfredRetiredFlagTests(unittest.TestCase):
    def test_retired_flag_fails_visibly_before_sending(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / "alfred_push_to_kindle.sh"
            shutil.copyfile(Path(__file__).with_name(wrapper.name), wrapper)
            commands = root / "bin"
            commands.mkdir()
            calls = root / "calls"
            for name in ("osascript", "pbpaste"):
                command = commands / name
                command.write_text(
                    "#!/bin/bash\n"
                    'echo "' + name + ' $*" >> "$CALLS"\n'
                    'if [[ "$1" == "-e" ]]; then\n'
                    '  echo "https://example.com/article"\n'
                    "else\n"
                    '  cat >> "$CALLS"\n'
                    "fi\n"
                )
                command.chmod(0o755)
            python = root / ".venv/bin/python3"
            python.parent.mkdir(parents=True)
            python.write_text('#!/bin/bash\necho SEND >> "$CALLS"\n')
            python.chmod(0o755)
            env = dict(os.environ, PATH=f"{commands}:/usr/bin:/bin", CALLS=str(calls))
            for args in (("--save-to-bear",), ("", "--save-to-bear"), ("", "bear")):
                with self.subTest(args=args):
                    calls.write_text("")
                    result = subprocess.run(
                        ["/bin/bash", str(wrapper), *args],
                        env=env,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(64, result.returncode)
                    self.assertIn("Bear support was removed", result.stderr)
                    recorded = calls.read_text()
                    self.assertIn("Push to Kindle Failed", recorded)
                    self.assertNotIn("Push to Kindle Complete", recorded)
                    self.assertNotIn("SEND", recorded)
                    self.assertNotIn("osascript -e", recorded)


if __name__ == "__main__":
    unittest.main()
