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

ALREADY_SENT_STATUS=3

run_and_notify() {
    result=$("$@" 2>&1)
    local status=$?
    if [[ $status -eq $ALREADY_SENT_STATUS ]]; then
        return $status
    fi
    if [[ $status -eq 0 ]]; then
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

url=$("$PYTHON" "$PROJECT_DIR/active_browser_url.py" 2>/dev/null)
if [[ -z "$url" ]]; then
    url=$(pbpaste)
fi

run_and_notify "$PYTHON" "$PROJECT_DIR/send_to_kindle.py" "$url"
status=$?
if [[ $status -ne $ALREADY_SENT_STATUS ]]; then
    exit $status
fi

# Cancel is the default button; choosing it makes osascript exit non-zero.
if osascript - "$(echo "$result" | tail -1)" <<'APPLESCRIPT'
on run argv
    display alert "Send to Kindle Again?" message (item 1 of argv) as warning buttons {"Cancel", "Send Again"} default button "Cancel" cancel button "Cancel"
end run
APPLESCRIPT
then
    run_and_notify "$PYTHON" "$PROJECT_DIR/send_to_kindle.py" --resend "$url"
fi
