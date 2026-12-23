"""Parse Gmail RFC822 messages into delivery-ready Kindle email documents."""

from __future__ import annotations

import email
import re
from dataclasses import dataclass
from email.message import Message
from html import escape as html_escape
from typing import NewType

from kindle_html_rendering import render_kindle_html_document

# A Gmail IMAP UID assigned by one mailbox, not an email Message-ID header.
GmailImapUid = NewType("GmailImapUid", str)
# A Gmail email Message-ID header that remains stable across mailboxes.
GmailEmailMessageId = NewType("GmailEmailMessageId", str)


@dataclass(frozen=True)
class GmailKindleMessage:
    """A parsed Gmail message with typed IMAP and email identifiers."""

    imap_uid: GmailImapUid
    subject: str
    sender: str
    date: str
    message_id: GmailEmailMessageId | None
    html_body: str


def parse_gmail_message_for_kindle(
    *, imap_uid: GmailImapUid, raw_message_bytes: bytes
) -> GmailKindleMessage:
    """Parse one RFC822 Gmail message into sanitized Kindle HTML."""
    message = email.message_from_bytes(raw_message_bytes)
    subject = _decode_email_header(message.get("Subject")) or "Email"
    sender = _decode_email_header(message.get("From"))
    date = _decode_email_header(message.get("Date"))
    raw_message_id = (message.get("Message-ID") or "").strip()
    message_id = GmailEmailMessageId(raw_message_id) if raw_message_id else None
    body_html = _extract_gmail_body_html(message)
    html_body = _render_gmail_message_html(
        subject=subject, sender=sender, date=date, body_html=body_html
    )
    return GmailKindleMessage(
        imap_uid=imap_uid,
        subject=subject,
        sender=sender,
        date=date,
        message_id=message_id,
        html_body=html_body,
    )


def _extract_gmail_body_html(message: Message) -> str:
    html_part = None
    text_part = None
    if message.is_multipart():
        for part in message.walk():
            if part.get_content_maintype() == "multipart":
                continue
            disposition = (part.get("Content-Disposition") or "").lower()
            if "attachment" in disposition:
                continue
            content_type = part.get_content_type()
            decoded = _decode_email_part(part)
            if content_type == "text/html" and decoded and html_part is None:
                html_part = _clean_gmail_html(decoded)
            elif content_type == "text/plain" and decoded and text_part is None:
                text_part = _render_plain_email_text(decoded)
    else:
        decoded = _decode_email_part(message)
        if message.get_content_type() == "text/html":
            html_part = _clean_gmail_html(decoded)
        else:
            text_part = _render_plain_email_text(decoded)
    return html_part or text_part or "<p>(No readable email body found.)</p>"


def _decode_email_part(part: Message) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        payload = part.get_payload()
        return payload if isinstance(payload, str) else ""
    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def _decode_email_header(value: str | None) -> str:
    if not value:
        return ""
    parts = []
    for chunk, charset in email.header.decode_header(value):
        if isinstance(chunk, bytes):
            try:
                parts.append(chunk.decode(charset or "utf-8", errors="replace"))
            except LookupError:
                # Raw non-ASCII headers are reported as charset "unknown-8bit".
                parts.append(chunk.decode("utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts).strip()


def _clean_gmail_html(value: str) -> str:
    value = re.sub(
        r"<script\b[^>]*>.*?</script>", "", value, flags=re.IGNORECASE | re.DOTALL
    )
    value = re.sub(
        r"<style\b[^>]*>.*?</style>", "", value, flags=re.IGNORECASE | re.DOTALL
    )
    body_match = re.search(
        r"<body\b[^>]*>(.*?)</body>", value, flags=re.IGNORECASE | re.DOTALL
    )
    value = body_match.group(1) if body_match else value
    return re.sub(
        r"\s(on\w+)=([\"']).*?\2", "", value, flags=re.IGNORECASE | re.DOTALL
    ).strip()


def _render_plain_email_text(value: str) -> str:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", value) if p.strip()]
    return "\n".join(
        f"<p>{html_escape(paragraph).replace(chr(10), '<br/>')}</p>"
        for paragraph in paragraphs
    )


def _render_gmail_message_html(
    *, subject: str, sender: str, date: str, body_html: str
) -> str:
    metadata_html = "".join(
        f"<p><strong>{label}:</strong> {html_escape(value)}</p>"
        for label, value in (("From", sender), ("Date", date))
        if value
    )
    header_html = f"<section>{metadata_html}</section><hr/>" if metadata_html else ""
    return render_kindle_html_document(
        title=subject, content_html=header_html + body_html
    )
