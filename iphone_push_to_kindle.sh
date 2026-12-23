#!/bin/bash
set -euo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"

PROJECT_DIR="$HOME/dev/projects/push-to-kindle"
LOG_DIR="$HOME/logs"
LOG_FILE="$LOG_DIR/iphone-push-to-kindle.log"
mkdir -p "$LOG_DIR"

URL="${1:-}"
RESEND=()
if [[ "${2:-}" == "--resend" ]]; then
  RESEND=(--resend)
fi
if [[ -z "$URL" && ! -t 0 ]]; then
  URL="$(cat | tr -d '\r' | head -n 1)"
fi

{
  echo "--- $(date '+%Y-%m-%d %H:%M:%S') ---"
  echo "input: ${URL:-<empty>}"
} >> "$LOG_FILE"

if [[ -z "$URL" ]]; then
  echo "Usage: iphone_push_to_kindle.sh <url>" | tee -a "$LOG_FILE" >&2
  exit 64
fi

cd "$PROJECT_DIR"
# macOS bash 3.2 treats an empty array as unset under `set -u`.
status=0
"$PROJECT_DIR/.venv/bin/python3" send_to_kindle.py ${RESEND[@]+"${RESEND[@]}"} "$URL" </dev/null 2>&1 | tee -a "$LOG_FILE" || status=$?

# Status 3 means already sent. Exit 0 so the Shortcut can read the
# "Already sent on ..." output and offer to call again with --resend.
if [[ $status -eq 3 ]]; then
  exit 0
fi
exit "$status"
