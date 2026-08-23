"""Small dependency-free Markdown renderer for local Kindle file delivery."""

from __future__ import annotations

import re
from html import escape as html_escape


def render_markdown_for_kindle(*, markdown_text: str) -> str:
    """Render basic Markdown blocks and inline syntax as a Kindle HTML fragment."""
    lines = markdown_text.splitlines()
    blocks: list[str] = []
    paragraph: list[str] = []
    list_items: list[str] = []
    blockquote: list[str] = []
    code_lines: list[str] = []
    in_code_block = False

    def flush_paragraph() -> None:
        if paragraph:
            blocks.append(
                f"<p>{_render_markdown_inline_for_kindle(' '.join(paragraph))}</p>"
            )
            paragraph.clear()

    def flush_list() -> None:
        if list_items:
            blocks.append(
                "<ul>" + "".join(f"<li>{item}</li>" for item in list_items) + "</ul>"
            )
            list_items.clear()

    def flush_blockquote() -> None:
        if blockquote:
            blocks.append(
                "<blockquote>"
                f"{_render_markdown_inline_for_kindle(' '.join(blockquote))}"
                "</blockquote>"
            )
            blockquote.clear()

    def flush_code_block() -> None:
        if code_lines:
            escaped_code = html_escape("\n".join(code_lines))
            blocks.append(f"<pre><code>{escaped_code}</code></pre>")
            code_lines.clear()

    for raw_line in lines:
        line = raw_line.rstrip()
        stripped = line.strip()

        if stripped.startswith("```"):
            if in_code_block:
                flush_code_block()
                in_code_block = False
            else:
                flush_paragraph()
                flush_list()
                flush_blockquote()
                in_code_block = True
            continue

        if in_code_block:
            code_lines.append(line)
            continue

        if not stripped:
            flush_paragraph()
            flush_list()
            flush_blockquote()
            continue

        heading = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading:
            flush_paragraph()
            flush_list()
            flush_blockquote()
            level = len(heading.group(1))
            blocks.append(
                f"<h{level}>{_render_markdown_inline_for_kindle(heading.group(2))}</h{level}>"
            )
            continue

        item = re.match(r"^(?:[-*+]|\d+\.)\s+(.+)$", stripped)
        if item:
            flush_paragraph()
            flush_blockquote()
            list_items.append(_render_markdown_inline_for_kindle(item.group(1)))
            continue

        quote = re.match(r"^>\s?(.*)$", stripped)
        if quote:
            flush_paragraph()
            flush_list()
            blockquote.append(quote.group(1))
            continue

        flush_list()
        flush_blockquote()
        paragraph.append(stripped)

    flush_code_block()
    flush_paragraph()
    flush_list()
    flush_blockquote()
    return "\n".join(blocks)


def _render_markdown_inline_for_kindle(text: str) -> str:
    code_spans: list[str] = []

    def store_code_span(match: re.Match[str]) -> str:
        code_spans.append(f"<code>{html_escape(match.group(1))}</code>")
        return f"\0CODE{len(code_spans) - 1}\0"

    protected = re.sub(r"`([^`]+)`", store_code_span, text)
    escaped = html_escape(protected)
    escaped = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img src="\2" alt="\1"/>', escaped)
    escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
    for index, code_span in enumerate(code_spans):
        escaped = escaped.replace(f"\0CODE{index}\0", code_span)
    return escaped
