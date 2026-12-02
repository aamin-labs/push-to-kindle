"""Find the URL of the page open in the frontmost browser (Ardia or Brave).

Used by alfred_push_to_kindle.sh. Reading the *frontmost* browser matters:
asking one fixed browser for its URL sends whatever that browser has open,
even when you are looking at a different browser.
"""

import json
import os
import shutil
import subprocess
import sys
from typing import Callable

FRONTMOST_APP_SCRIPT = (
    'tell application "System Events" to get name of first application '
    "process whose frontmost is true"
)
BRAVE_URL_SCRIPT = (
    'tell application "Brave Browser" to get URL of active tab of front window'
)
# Alfred runs scripts with a thin PATH, and Ardia installs its CLI here.
EXTRA_PATH_DIRS = ("~/.local/bin", "/opt/homebrew/bin", "/usr/local/bin")

Runner = Callable[[list], str]


# Runs a command and returns its stdout, or "" when it fails or times out.
def run_command(command: list) -> str:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


# Picks the active tab of the focused window from `ardia windows --json` output.
def url_from_ardia_windows(windows_json: str) -> str:
    try:
        windows = json.loads(windows_json)
    except json.JSONDecodeError:
        return ""
    for window in windows:
        if not window.get("focused"):
            continue
        for tab in window.get("tabs", []):
            if tab.get("active"):
                return tab.get("url", "")
    return ""


# Returns the frontmost browser's current URL, or "" if it is not Ardia or Brave.
def active_browser_url(runner: Runner = run_command) -> str:
    app = runner(["osascript", "-e", FRONTMOST_APP_SCRIPT])
    if app == "Ardia":
        search_path = os.pathsep.join(
            [os.path.expanduser(d) for d in EXTRA_PATH_DIRS]
            + [os.environ.get("PATH", "")]
        )
        ardia = shutil.which("ardia", path=search_path)
        if not ardia:
            return ""
        return url_from_ardia_windows(runner([ardia, "windows", "--json"]))
    if app == "Brave Browser":
        url = runner(["osascript", "-e", BRAVE_URL_SCRIPT])
        return "" if url == "missing value" else url
    return ""


def main() -> int:
    print(active_browser_url())
    return 0


if __name__ == "__main__":
    sys.exit(main())
