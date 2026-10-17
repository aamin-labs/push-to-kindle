#!/usr/bin/env python3
"""Send a web article to Kindle via Amazon's Personal Documents Service."""

import argparse
from pathlib import Path

from article_extraction import KindleArticleExtractor
from kindle_cli_environment import load_kindle_command_environment
from kindle_delivery import load_kindle_delivery_service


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
            service.deliver_url_to_kindle(
                args.url,
                include_images=not args.no_images,
                dry_run=args.dry_run,
                preview_directory=args.output_dir,
            )
    except Exception as exc:
        parser.exit(
            status=1, message=f"Kindle article delivery command failed: {exc}\n"
        )


if __name__ == "__main__":
    main()
