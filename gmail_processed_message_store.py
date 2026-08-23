"""Processed-message tracking for Gmail-to-Kindle polling."""

from __future__ import annotations

from pathlib import Path

from gmail_message_parsing import GmailEmailMessageId, GmailImapUid
from json_dict_store import JsonDictStore


class GmailProcessedMessageStore:
    """Track delivered Gmail messages by Message-ID, falling back to IMAP UID."""

    def __init__(
        self,
        state_path: Path | None = None,
        json_store: JsonDictStore | None = None,
    ):
        self._state_path = state_path or (
            Path.home() / "logs" / "kindle-email-processed.json"
        )
        self._json_store = json_store or JsonDictStore()

    def has_processed_gmail_message(
        self,
        *,
        message_id: GmailEmailMessageId | None,
        imap_uid: GmailImapUid,
    ) -> bool:
        """Return whether a Gmail message was already delivered to Kindle."""
        processed_messages = self._json_store.load_json_dict(self._state_path)
        return bool(processed_messages.get(self._tracking_key(message_id, imap_uid)))

    def record_processed_gmail_message(
        self,
        *,
        message_id: GmailEmailMessageId | None,
        imap_uid: GmailImapUid,
        subject: str,
    ) -> None:
        """Persist one delivered Gmail message using Message-ID or its IMAP UID fallback."""
        self._json_store.update_json_dict(
            self._state_path, self._tracking_key(message_id, imap_uid), subject
        )

    @staticmethod
    def _tracking_key(
        message_id: GmailEmailMessageId | None, imap_uid: GmailImapUid
    ) -> str:
        return message_id or imap_uid
