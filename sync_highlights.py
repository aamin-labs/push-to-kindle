#!/usr/bin/env python3
"""Sync Kindle highlights into Bear notes as inline ==highlights==."""

import argparse
from pathlib import Path

from kindle_cli_environment import load_kindle_command_environment
from kindle_highlight_sync import KindleHighlightSyncService

CLIPPINGS_PATH = Path("/Volumes/Kindle/documents/My Clippings.txt")


def main() -> None:
    load_kindle_command_environment()

    parser = argparse.ArgumentParser(
        description="Sync Kindle highlights into Bear notes."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would happen without touching Bear.",
    )
    parser.add_argument(
        "--clippings",
        metavar="PATH",
        default=str(CLIPPINGS_PATH),
        help="Path to My Clippings.txt",
    )
    args = parser.parse_args()

    clippings_path = Path(args.clippings)
    try:
        if not clippings_path.exists():
            raise FileNotFoundError(f"Clippings file not found: {clippings_path}")
        service = KindleHighlightSyncService()
        result = service.synchronize_kindle_highlights(
            clippings_path, dry_run=args.dry_run
        )
    except Exception as exc:
        parser.exit(status=1, message=f"Kindle highlight sync command failed: {exc}\n")
    for message in result.messages:
        print(message)


if __name__ == "__main__":
    main()
