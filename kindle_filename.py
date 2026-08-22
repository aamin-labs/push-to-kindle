"""Kindle-safe attachment filename generation."""


def sanitize_kindle_filename(title: str, *, max_characters: int = 80) -> str:
    """Replace attachment-unsafe title characters and limit the result to max_characters."""
    return "".join(
        character if character.isalnum() or character in " -_" else "_"
        for character in title[:max_characters]
    )
