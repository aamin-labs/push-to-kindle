"""Kindle HTML document rendering with reading-oriented styles and metadata."""

from __future__ import annotations

import textwrap
from html import escape as html_escape


def render_kindle_html_document(
    *, title: str, content_html: str, author: str = ""
) -> str:
    """Wrap an HTML fragment in a complete UTF-8 Kindle reading document."""
    escaped_title = html_escape(title)
    escaped_author = html_escape(author)
    author_meta = (
        f'<meta name="author" content="{escaped_author}">\n          '
        f'<meta name="dc.creator" content="{escaped_author}">'
        if author
        else ""
    )
    return textwrap.dedent(
        f"""\
        <!DOCTYPE html>
        <html lang="en">
        <head>
          <meta charset="UTF-8">
          <title>{escaped_title}</title>
          {author_meta}
          <style>
            body {{ font-family: Georgia, serif; line-height: 1.6; max-width: 680px;
                   margin: 2em auto; padding: 0 1em; color: #111; }}
            h1 {{ font-size: 1.6em; margin-bottom: 0.3em; }}
            h2, h3 {{ margin-top: 1.4em; }}
            p {{ margin: 0.8em 0; }}
            blockquote {{ border-left: 3px solid #ccc; margin: 1em 0; padding-left: 1em;
                          color: #555; }}
            pre, code {{ font-family: monospace; background: #f4f4f4; padding: 0.2em 0.4em; }}
            img {{ max-width: 100%; height: auto; display: block; margin: 1em auto; }}
            figure {{ margin: 1em 0; }}
          </style>
        </head>
        <body>
          <h1>{escaped_title}</h1>
          {content_html}
        </body>
        </html>
        """
    )
