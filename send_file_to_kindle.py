#!/usr/bin/env python3
"""Send a local file to Kindle via Amazon's Personal Documents Service."""

import argparse

from kindle_cli_environment import load_kindle_command_environment
from kindle_delivery import load_kindle_delivery_service


def main() -> None:
    load_kindle_command_environment()

    parser = argparse.ArgumentParser(description="Send a local file to your Kindle.")
    parser.add_argument("path", help="Path to the file to send")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate the file without sending",
    )
    args = parser.parse_args()

    try:
        service = load_kindle_delivery_service(extractor=None)
        service.deliver_file_to_kindle(args.path, dry_run=args.dry_run)
    except Exception as exc:
        parser.exit(status=1, message=f"Kindle file delivery command failed: {exc}\n")


if __name__ == "__main__":
    main()
