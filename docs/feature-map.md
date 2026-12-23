# Feature map

Source inventory checked on 2026-10-17. Implemented means present in the current code. It does not establish live Gmail delivery, Kindle receipt, or installed automation.

## Delivery and capture

| Feature | Entry point | Implementation | Existing automated checks |
| --- | --- | --- | --- |
| Send a web article as readable HTML, with optional embedded images | `send_to_kindle.py URL`, `--no-images` | [article_extraction.py](../article_extraction.py), [kindle_delivery.py](../kindle_delivery.py), [kindle_html_rendering.py](../kindle_html_rendering.py) | [test_article_extraction.py](../test_article_extraction.py), [test_kindle_delivery.py](../test_kindle_delivery.py) |
| Route X URLs through defuddle and send EPUB | `send_to_kindle.py URL` with an X, Twitter, or defuddle URL | [article_link.py](../article_link.py) owns host aliases and defuddle addresses. [article_extraction.py](../article_extraction.py), [kindle_epub_conversion.py](../kindle_epub_conversion.py). Sending requires pandoc. [kindle_epub_media_links.lua](../kindle_epub_media_links.lua) replaces embedded video and audio with links. | Routing checks in [test_article_link.py](../test_article_link.py), [test_article_extraction.py](../test_article_extraction.py), and [test_kindle_delivery.py](../test_kindle_delivery.py). [test_kindle_epub_conversion.py](../test_kindle_epub_conversion.py) runs real pandoc when installed. No real defuddle integration check. |
| Send a local HTML fragment with an optional title override | `send_to_kindle.py --html-file PATH --title TITLE` | [article_extraction.py](../article_extraction.py), [kindle_delivery.py](../kindle_delivery.py) | Workflow checks in [test_kindle_delivery.py](../test_kindle_delivery.py) use a fake extractor. [test_kindle_commands.py](../test_kindle_commands.py) runs the real local HTML CLI without SMTP credentials. |
| Send a local file, converting Markdown to HTML and preserving other file bytes and names | `send_file_to_kindle.py PATH` | [kindle_delivery.py](../kindle_delivery.py), [kindle_markdown_rendering.py](../kindle_markdown_rendering.py) | File validation, attachment bytes, filenames, and Markdown checks in [test_kindle_delivery.py](../test_kindle_delivery.py) |
| Preview without sending | `--dry-run` on article, file, and Gmail commands; `--output-dir` on article and Gmail previews | [kindle_delivery.py](../kindle_delivery.py), [gmail_to_kindle.py](../gmail_to_kindle.py). HTML articles produce HTML previews. EPUB articles produce Markdown previews without running pandoc. Article and Gmail commands accept `--output-dir` and create isolated run directories. Equal Gmail subjects get distinct filenames. Local files are validated without a separate preview. | [test_kindle_delivery.py](../test_kindle_delivery.py), [test_gmail_to_kindle.py](../test_gmail_to_kindle.py) |
| Send Gmail messages bearing the Kindle label, then update labels and remember processed messages | `poll_gmail_to_kindle.py`, `--limit`, `--dry-run` | [gmail_to_kindle.py](../gmail_to_kindle.py), [gmail_message_parsing.py](../gmail_message_parsing.py), [gmail_processed_message_store.py](../gmail_processed_message_store.py). [kindle_delivery.py](../kindle_delivery.py) sends or previews each message and owns SMTP settings. A failed message is reported and retried next poll without stopping later ones. | Fake IMAP and SMTP workflows, repeat-send prevention, per-message failures, operation failures, and preview checks in [test_gmail_to_kindle.py](../test_gmail_to_kindle.py) |
| Ask before sending a link again | `send_to_kindle.py URL`, `--resend`; Alfred and iPhone wrappers | [sent_link_register.py](../sent_link_register.py) owns link matching and storage, using [article_link.py](../article_link.py) for equivalent hosts. [kindle_delivery.py](../kindle_delivery.py) checks before fetching and records after SMTP acceptance. [send_to_kindle.py](../send_to_kindle.py) asks, or exits 3 without a terminal. | [test_sent_link_register.py](../test_sent_link_register.py), [test_kindle_delivery.py](../test_kindle_delivery.py), [test_kindle_commands.py](../test_kindle_commands.py), [test_push_wrapper_resend.py](../test_push_wrapper_resend.py). iCloud syncing and the iPhone Shortcut need live checks. |
| Deliver attachments by SMTP | Shared by article, file, and Gmail workflows | [kindle_smtp_sender.py](../kindle_smtp_sender.py) | Workflow tests use fake senders. [test_kindle_smtp_sender.py](../test_kindle_smtp_sender.py) checks authenticated TLS call order and serialized MIME attachment bytes with mocked SMTP. SMTP acceptance and device receipt need live checks. |

## Saved state

Gmail polling remembers processed messages through [gmail_processed_message_store.py](../gmail_processed_message_store.py) and [json_dict_store.py](../json_dict_store.py).

The default state file is `~/logs/kindle-email-processed.json`. [test_json_dict_store.py](../test_json_dict_store.py) and the Gmail tests cover persistence.

Sent links are stored by [sent_link_register.py](../sent_link_register.py) in iCloud Drive at `App Data/push-to-kindle/sent-links.json`, or `~/logs/kindle-sent-links.json` without iCloud Drive. `KINDLE_SENT_LINKS_PATH` overrides both.

## Shortcuts and scheduling

| Feature | Entry point | Current behavior | Existing automated checks |
| --- | --- | --- | --- |
| Send from Alfred using a selected file, frontmost Ardia or Brave URL, or clipboard | [alfred_push_to_kindle.sh](../alfred_push_to_kindle.sh), [active_browser_url.py](../active_browser_url.py) | Selected files use file delivery. Otherwise the frontmost browser's active tab is used; any other frontmost app falls back to clipboard. macOS alerts report command outcome. Retired Bear arguments fail before sending. | [test_alfred_push_to_kindle.py](../test_alfred_push_to_kindle.py) checks retired arguments with mocked macOS commands and sender. [test_active_browser_url.py](../test_active_browser_url.py) checks browser selection with a fake command runner. |
| Send an iPhone Shortcut URL through SSH to the Mac mini | [iphone_push_to_kindle.sh](../iphone_push_to_kindle.sh) | Accepts the quoted URL argument, sets Homebrew PATH, invokes article delivery, and logs to `~/logs/iphone-push-to-kindle.log`. | [test_push_wrapper_resend.py](../test_push_wrapper_resend.py) runs the wrapper with a fake sender. No SSH or Shortcut integration tests |
| Schedule Gmail polling through launchd | Examples in [README](../README.md) | Setup guidance exists. No launchd plist is tracked in this repo. Installation and live jobs are unverified here. | None |

## Verification boundaries

The root test suite runs with `.venv/bin/python3 -m unittest discover -v` after dependencies are installed. [test_kindle_commands.py](../test_kindle_commands.py) covers environment loading and command failure messages.

The [CI workflow](../.github/workflows/ci.yml) installs development dependencies and runs Ruff lint, formatting checks, and the full unit suite on Python 3.10 and 3.12. The suite includes a real local HTML CLI smoke check. No live credentials are required. Hosted CI results are separate from local verification.

After the agent-readiness changes on 2026-10-17, all 37 unit tests passed locally. Regression checks cover concurrent article previews, repeated previews, equal Gmail subjects, requested output directories, and rejection of `--output-dir` without `--dry-run`. The real local HTML CLI also produced isolated previews without credentials. Live checks require the relevant service, device, or macOS app. A successful command or SMTP send does not prove that Amazon delivered the document to the Kindle.

## Preview output ownership

[kindle_preview_output.py](../kindle_preview_output.py) owns isolated preview directories and collision-free filenames. Each article preview gets one run directory. Each Gmail poll shares one run directory across its previewed messages. Directories persist for inspection; the caller manages retention. Defaults use the current directory for articles and the system temporary directory for Gmail.

Dry-run URL extraction still fetches websites. Gmail dry-run still logs into IMAP and reads messages and processed-state tracking, but does not send SMTP mail or update labels/state. Local-file dry-run reports the source path rather than a rendered output. [README](../README.md#preview-behavior) describes these differences.
