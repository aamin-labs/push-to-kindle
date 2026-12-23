#!/usr/bin/env python3
"""Send Gmail messages labelled for Kindle as HTML attachments."""

import argparse
import sys
from pathlib import Path

from gmail_to_kindle import GmailMessageFailure, load_gmail_to_kindle_poller
from kindle_cli_environment import load_kindle_command_environment
from kindle_delivery import KindlePreviewDelivery


def main() -> None:
    load_kindle_command_environment()
    parser = argparse.ArgumentParser(
        description="Poll a Gmail label and send emails to Kindle."
    )
    parser.add_argument(
        "--limit", type=int, default=10, help="Maximum labelled emails to attempt"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Read Gmail over IMAP and write previews without sending or changing labels/state",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Parent directory for a unique preview run directory; requires --dry-run",
    )
    args = parser.parse_args()

    if args.output_dir is not None and not args.dry_run:
        parser.error("--output-dir requires --dry-run")

    try:
        results = load_gmail_to_kindle_poller().poll_gmail_label_for_kindle(
            limit=args.limit,
            dry_run=args.dry_run,
            preview_directory=args.output_dir,
        )
    except Exception as exc:
        parser.exit(
            status=1, message=f"Gmail to Kindle polling command failed: {exc}\n"
        )

    if not results:
        print("No Kindle-labelled emails found.")
        return
    failed = False
    for result in results:
        if isinstance(result, GmailMessageFailure):
            failed = True
            print(
                f"Email not delivered, will retry next poll: "
                f"{result.description}: {result.error}",
                file=sys.stderr,
            )
        elif isinstance(result, KindlePreviewDelivery):
            print(f"Previewed email: {result.title} -> {result.preview_path}")
        else:
            print(f"Sent email to Kindle: {result.title}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
