#!/usr/bin/env python3
"""Send Gmail messages labelled for Kindle as HTML attachments."""

import argparse

from gmail_to_kindle import load_gmail_to_kindle_poller
from kindle_cli_environment import load_kindle_command_environment
from kindle_delivery import KindlePreviewDelivery


def main() -> None:
    load_kindle_command_environment()
    parser = argparse.ArgumentParser(
        description="Poll a Gmail label and send emails to Kindle."
    )
    parser.add_argument(
        "--limit", type=int, default=10, help="Maximum labelled emails to process"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Write HTML previews instead of sending"
    )
    args = parser.parse_args()

    try:
        results = load_gmail_to_kindle_poller().poll_gmail_label_for_kindle(
            limit=args.limit, dry_run=args.dry_run
        )
    except Exception as exc:
        parser.exit(
            status=1, message=f"Gmail to Kindle polling command failed: {exc}\n"
        )

    if not results:
        print("No Kindle-labelled emails found.")
        return
    for result in results:
        if isinstance(result, KindlePreviewDelivery):
            print(f"Previewed email: {result.title} -> {result.preview_path}")
        else:
            print(f"Sent email to Kindle: {result.title}")


if __name__ == "__main__":
    main()
