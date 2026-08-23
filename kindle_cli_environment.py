"""Shared environment loading for Kindle command-line entry points."""

from pathlib import Path


# Loads the repository .env file when optional python-dotenv support is installed.
def load_kindle_command_environment() -> None:
    try:
        from dotenv import load_dotenv
    except ModuleNotFoundError:
        return
    load_dotenv(Path(__file__).with_name(".env"))
