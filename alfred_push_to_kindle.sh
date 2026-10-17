#!/bin/bash

for arg in "$@"; do
    if [[ "$arg" == "--save-to-bear" || "${2:-}" == "bear" ]]; then
        message="Bear support was removed. Remove the old Bear trigger or its extra argument in Alfred."
        echo "$message" >&2
        osascript - "$message" <<'APPLESCRIPT'
on run argv
    display alert "Push to Kindle Failed" message (item 1 of argv) as critical
end run
APPLESCRIPT
        exit 64
    fi
done

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="$PROJECT_DIR/.venv/bin/python3"

run_and_notify() {
    if result=$("$@" 2>&1); then
        notification=$(echo "$result" | tail -1)
        osascript - "$notification" <<'APPLESCRIPT'
on run argv
    display alert "Push to Kindle Complete" message (item 1 of argv) as informational
end run
APPLESCRIPT
        return 0
    fi

    osascript - "$result" <<'APPLESCRIPT'
on run argv
    display alert "Push to Kindle Failed" message (item 1 of argv) as critical
end run
APPLESCRIPT
    return 1
}

if [ -n "$1" ] && [ -f "$1" ]; then
    run_and_notify "$PYTHON" "$PROJECT_DIR/send_file_to_kindle.py" "$1"
    exit $?
fi

as_cmd='tell application "Brave Browser" to get URL of active tab of front window'
url=$(osascript -e "$as_cmd" 2>/dev/null)
if [[ -z "$url" || "$url" == "missing value" ]]; then
    url=$(pbpaste)
fi

run_and_notify "$PYTHON" "$PROJECT_DIR/send_to_kindle.py" "$url"
