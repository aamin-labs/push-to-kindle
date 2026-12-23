#!/usr/bin/env python3
"""Send a web article to Kindle via Amazon's Personal Documents Service."""

import argparse
import sys
from pathlib import Path

from article_extraction import KindleArticleExtractor
from kindle_cli_environment import load_kindle_command_environment
from kindle_delivery import load_kindle_delivery_service
from sent_link_register import LinkAlreadySentError

# The Alfred and iPhone wrappers rely on this status to offer a resend.
ALREADY_SENT_EXIT_STATUS = 3


def _confirm_resend(message: str) -> bool:
    """Ask at a terminal; anywhere else, decline so the caller can ask instead."""
    print(message)
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return False
    try:
        return input("Send again? [y/N] ").strip().lower() in {"y", "yes"}
    except EOFError:
        return False


def main() -> None:
    load_kindle_command_environment()

    parser = argparse.ArgumentParser(description="Send a web article to your Kindle.")
    parser.add_argument("url", nargs="?", help="URL of the article to send")
    parser.add_argument(
        "--html-file",
        metavar="PATH",
        help="Send a pre-rendered HTML fragment file instead of fetching a URL",
    )
    parser.add_argument(
        "--title",
        metavar="TITLE",
        help="Override the article title (useful with --html-file)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Write an HTML or Markdown preview without sending; URLs still use network",
    )
    parser.add_argument(
        "--no-images",
        action="store_true",
        help="Skip downloading and embedding images",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Parent directory for a unique preview run directory; requires --dry-run",
    )
    parser.add_argument(
        "--resend",
        action="store_true",
        help="Send a URL even if the register shows it was already sent",
    )
    args = parser.parse_args()

    if args.output_dir is not None and not args.dry_run:
        parser.error("--output-dir requires --dry-run")

    if not args.html_file and not args.url:
        parser.error("provide a URL or --html-file PATH")

    try:
        service = load_kindle_delivery_service(KindleArticleExtractor())
        if args.html_file:
            service.deliver_html_file_to_kindle(
                args.html_file,
                title_override=args.title,
                dry_run=args.dry_run,
                preview_directory=args.output_dir,
            )
        else:
            options = {
                "include_images": not args.no_images,
                "dry_run": args.dry_run,
                "preview_directory": args.output_dir,
            }
            try:
                service.deliver_url_to_kindle(args.url, resend=args.resend, **options)
            except LinkAlreadySentError as exc:
                if not _confirm_resend(str(exc)):
                    parser.exit(status=ALREADY_SENT_EXIT_STATUS)
                service.deliver_url_to_kindle(args.url, resend=True, **options)
    except Exception as exc:
        parser.exit(
            status=1, message=f"Kindle article delivery command failed: {exc}\n"
        )


if __name__ == "__main__":
    main()
