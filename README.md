# push-to-kindle

Send any web article to your Kindle in one command. Extracts the core content, strips clutter, and delivers it as a clean HTML document via your email.

See the [feature map](docs/feature-map.md) for implemented workflows, source files, test coverage, and known gaps.

## Installation

```bash
git clone https://github.com/aamin-labs/push-to-kindle.git
cd push-to-kindle
./setup.sh
```

## Configuration

Edit `.env` (created by setup):

```
KINDLE_EMAIL=yourname@kindle.com
```

See `.env.example` for SMTP settings.

**Prerequisites:**

1. Add your sending email to Amazon's approved senders list:
   Amazon account → Manage Your Content and Devices → Preferences → Personal Document Settings → Approved Personal Document E-mail List

2. Set `SMTP_SERVER`, `SMTP_USER`, and `SMTP_PASSWORD` in `.env`. Use an app-specific password, not your main account password.

## Usage

```bash
source .venv/bin/activate

# Send an article to Kindle
python3 send_to_kindle.py "https://example.com/article"

# Skip image downloading for faster sends
python3 send_to_kindle.py --no-images "https://example.com/article"

# Preview extraction without sending; still fetches the website
python3 send_to_kindle.py --dry-run --output-dir /tmp/kindle-review "https://example.com/article"

# Send a local file directly to Kindle
python3 send_file_to_kindle.py "/path/to/book.pdf"

# Send emails labelled "Kindle" in Gmail
python3 poll_gmail_to_kindle.py

# Preview labelled emails without sending; still logs into Gmail
python3 poll_gmail_to_kindle.py --dry-run
```

The article is extracted, wrapped in a clean HTML document, and delivered to your Kindle. It appears on your device within a minute or two.

## Repeat sends

Links sent from the command line, Alfred, or the iPhone wrapper are kept in a register. Sending one again shows the earlier date and title and asks first:

- **Terminal:** asks `Send again? [y/N]`. Without a terminal, the command prints `Already sent on ...` and exits with status 3.
- **Alfred:** shows an alert with **Cancel** as the default.
- **iPhone:** `iphone_push_to_kindle.sh URL` prints `Already sent on ...` and exits 0. The Shortcut can then offer to call `iphone_push_to_kindle.sh URL --resend`.

`send_to_kindle.py --resend URL` skips the question. Links match when they differ only by tracking tags, `#section`, `www.`, `http`/`https`, a trailing slash, or `twitter.com`/`x.com`. Only accepted sends are recorded. Dry runs, local files, and Gmail messages are not.

The register is a JSON file at `iCloud Drive/App Data/push-to-kindle/sent-links.json`, so Macs on one Apple account share it. A repeat sent before iCloud syncs can be missed. Without iCloud Drive it is `~/logs/kindle-sent-links.json`. Set `KINDLE_SENT_LINKS_PATH` to use another path. A damaged or unreadable register stops the send rather than being overwritten.

## Preview behavior

Article and Gmail commands accept `--output-dir PATH` with `--dry-run`. Each invocation creates a unique `kindle-preview-*` child directory and reports the actual preview paths. Equal email subjects get distinct filenames within a poll. Existing previews are preserved. Without `--output-dir`, articles use the current directory and Gmail uses the system temporary directory as the parent.

| Dry-run input | Reads and output | External effects |
| --- | --- | --- |
| Article URL | Fetches the article and optional images; writes HTML or Markdown | Website requests, no SMTP. EPUB preview does not run pandoc. |
| Local HTML | Reads a local fragment and writes HTML | No SMTP. Use HTML without remote assets for offline checks. |
| Local file | Reads/validates the source and prepares Markdown conversion when needed; reports the source path | No SMTP or separate rendered preview |
| Gmail label | Logs into IMAP, fetches messages, reads processed-state tracking, and writes HTML previews | No SMTP, processed-label updates, or processed-state writes |

Dry-run is not an offline guarantee. A successful send means SMTP submission, not verified Kindle receipt. See [CONTRIBUTING.md](CONTRIBUTING.md) for offline verification.

## Gmail label workflow

Use this when you want to push newsletters or long emails from your inbox to Kindle.

1. In Gmail, create a label named `Kindle`.
2. Apply that label to any email you want to read on Kindle.
3. Run:

```bash
python3 poll_gmail_to_kindle.py
```

The script selects the `Kindle` label over IMAP, converts each email body into a clean `.html` attachment, sends it to your Kindle address, adds the processed label `Kindle/Sent`, and removes the original `Kindle` label. A local seen file at `~/logs/kindle-email-processed.json` also prevents duplicate sends.

If one email cannot be read or sent, the script reports it, continues with the rest, and exits with status 1. The email keeps its `Kindle` label, so the next poll tries it again; remove the label to stop that. If the Gmail connection drops, the poll stops there and the next one picks up the rest. `--limit` (default 10) counts delivery attempts, including failed ones.

Add these to `.env` if they differ from your SMTP login:

```env
IMAP_SERVER=imap.gmail.com
IMAP_USER=you@gmail.com
IMAP_PASSWORD=your-gmail-app-password
KINDLE_GMAIL_LABEL=Kindle
KINDLE_PROCESSED_LABEL=Kindle/Sent
```

**Mac mini launchd example:** run every 5 minutes with a repo-owned wrapper or direct command:

```xml
<key>StartInterval</key>
<integer>300</integer>
<key>ProgramArguments</key>
<array>
  <string>/Users/yourname/dev/projects/push-to-kindle/.venv/bin/python3</string>
  <string>/Users/yourname/dev/projects/push-to-kindle/poll_gmail_to_kindle.py</string>
</array>
```

## Alfred workflow (macOS)

Trigger a send from either an article open in Brave or a selected Finder file:

1. Create a **Keyword** input and a **File Action** input
2. Connect both to the same **Run Script** action
3. Set the Run Script language to `/bin/bash` and input handling to **with input as argv**
4. Use this script:

```bash
PROJECT_DIR="/Users/yourname/dev/projects/push-to-kindle"
bash "$PROJECT_DIR/alfred_push_to_kindle.sh" "$1"
```

The wrapper checks Alfred's argv first. If `$1` is a selected file, it sends that file directly; otherwise it grabs the active tab URL of whichever browser is in front (Ardia or Brave) and falls back to the clipboard when another app is in front. Markdown files (`.md` / `.markdown`) are converted to `.html` attachments before sending so headers, lists, links, code blocks, and quotes render more readably on Kindle; other files are sent unchanged.

## How it works

**URL path (normal articles):**
1. Fetches the page with `requests` / `trafilatura`
2. Extracts article content with `trafilatura`
3. Downloads and embeds images as base64 data URIs (skip with `--no-images`)
4. Wraps it in a minimal HTML document with readable typography
5. Sends it via SMTP

**Selected file path (Finder / Alfred File Action):**
1. Validates the selected path is a readable file
2. Converts Markdown files to `.html` attachments without changing the source file
3. Sends other attachments via SMTP using the original filename

**defuddle.md path (hard-to-extract articles, e.g. X/Twitter):**
1. Script detects `https://defuddle.md/*` URLs automatically, and rewrites `x.com` and `twitter.com` URLs to `https://defuddle.md/x.com/*`
2. Fetches clean markdown directly from the defuddle.md API (`text/markdown` response with YAML frontmatter)
3. Converts to EPUB using pandoc — renders better than HTML for markdown content on Kindle
4. Sends EPUB to Kindle

> **Requires:** pandoc installed (`brew install pandoc`).

## Requirements

- Python 3.10+
- SMTP credentials for the sender account
- Amazon Kindle with Personal Documents enabled

## License

MIT

## Remove retired local integrations

Bear integration, highlight sync, and Kindle Manager have been removed. Old Alfred triggers that pass `--save-to-bear` or the second argument `bear` now fail with an alert. Remove those triggers or the extra argument.

An old highlight-sync LaunchAgent can remain installed outside this repository. To stop it and move its plist to recoverable Trash, run in Terminal:

```bash
launchctl bootout "gui/$(id -u)/com.aamin.kindle-sync"
if [ -f "$HOME/Library/LaunchAgents/com.aamin.kindle-sync.plist" ]; then
    mv "$HOME/Library/LaunchAgents/com.aamin.kindle-sync.plist" "$HOME/.Trash/com.aamin.kindle-sync.$(date +%Y%m%d-%H%M%S).plist"
fi
```

If the job is already unloaded, `bootout` reports that the service was not found. The plist still needs moving to prevent loading at the next login. Existing notes, highlights, and log files are preserved.
