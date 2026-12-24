"""Poll a Gmail label and deliver unprocessed messages to Kindle."""

from __future__ import annotations

import imaplib
import os
import ssl
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from gmail_message_parsing import GmailImapUid, parse_gmail_message_for_kindle
from gmail_processed_message_store import GmailProcessedMessageStore
from kindle_delivery import (
    KindleDeliveryOutcome,
    KindleDeliveryService,
    load_kindle_delivery_service,
)
from kindle_preview_output import KindlePreviewWriter


class GmailImapClient(Protocol):
    """The IMAP operations required to poll and relabel Gmail messages."""

    def login(self, user: str, password: str): ...

    def select(self, mailbox: str): ...

    def uid(self, command: str, *args): ...

    def logout(self): ...


@dataclass(frozen=True)
class GmailMessageFailure:
    """A labelled message that could not be delivered and will be tried again."""

    description: str
    error: Exception


class GmailToKindlePoller:
    """Poll one Gmail label and deliver each unprocessed message to Kindle once."""

    def __init__(
        self,
        *,
        imap_server: str,
        imap_user: str,
        imap_password: str,
        delivery_service: KindleDeliveryService,
        label: str = "Kindle",
        processed_label: str = "Kindle/Sent",
        processed_message_store: GmailProcessedMessageStore | None = None,
        imap_factory=None,
    ):
        self._imap_server = imap_server
        self._imap_user = imap_user
        self._imap_password = imap_password
        self._label = label
        self._processed_label = processed_label
        self._delivery_service = delivery_service
        self._processed_message_store = (
            processed_message_store or GmailProcessedMessageStore()
        )
        self._imap_factory = imap_factory or self._default_gmail_imap_factory

    @staticmethod
    def _default_gmail_imap_factory(server: str) -> GmailImapClient:
        return imaplib.IMAP4_SSL(server, ssl_context=ssl.create_default_context())

    def poll_gmail_label_for_kindle(
        self,
        *,
        limit: int = 10,
        dry_run: bool = False,
        preview_directory: Path | None = None,
    ) -> list[KindleDeliveryOutcome | GmailMessageFailure]:
        """Attempt up to limit unprocessed Gmail messages, preserving state in dry runs.

        A message that cannot be fetched, parsed or delivered becomes a
        GmailMessageFailure, keeps its label for the next poll, and does not stop
        later messages unless the IMAP connection is lost. Failed deliveries count
        towards limit; unreadable messages do not.
        """
        if not (self._imap_server and self._imap_user and self._imap_password):
            raise RuntimeError(
                "Gmail IMAP configuration missing: IMAP_SERVER, IMAP_USER, and IMAP_PASSWORD"
            )

        imap = self._connect_to_gmail_imap()
        results: list[KindleDeliveryOutcome | GmailMessageFailure] = []
        attempts = 0
        # One preview directory holds the whole poll.
        preview_writer = None
        try:
            self._login_to_gmail_imap(imap)
            self._select_gmail_label(imap)
            imap_uids = self._search_gmail_imap_uids(imap)

            for imap_uid in imap_uids:
                if attempts >= limit:
                    break
                try:
                    raw_message_bytes = self._fetch_gmail_message(imap, imap_uid)
                except RuntimeError as exc:
                    results.append(GmailMessageFailure(f"UID {imap_uid}", exc))
                    if isinstance(exc.__cause__, (imaplib.IMAP4.abort, OSError)):
                        # The connection is gone, so every later fetch would fail too.
                        break
                    continue
                if not raw_message_bytes:
                    continue
                try:
                    gmail_message = parse_gmail_message_for_kindle(
                        imap_uid=imap_uid, raw_message_bytes=raw_message_bytes
                    )
                except Exception as exc:
                    results.append(GmailMessageFailure(f"UID {imap_uid}", exc))
                    continue
                if self._processed_message_store.has_processed_gmail_message(
                    message_id=gmail_message.message_id,
                    imap_uid=gmail_message.imap_uid,
                ):
                    continue

                if dry_run and preview_writer is None:
                    preview_writer = KindlePreviewWriter(preview_directory)
                attempts += 1
                try:
                    outcome = self._delivery_service.deliver_html_document_to_kindle(
                        gmail_message.subject,
                        gmail_message.html_body,
                        preview_writer=preview_writer,
                    )
                except Exception as exc:
                    results.append(GmailMessageFailure(gmail_message.subject, exc))
                    continue
                results.append(outcome)
                if dry_run:
                    continue

                self._mark_gmail_message_labels_processed(imap, imap_uid)
                try:
                    self._processed_message_store.record_processed_gmail_message(
                        message_id=gmail_message.message_id,
                        imap_uid=gmail_message.imap_uid,
                        subject=gmail_message.subject,
                    )
                except Exception as exc:
                    # The message was sent, so it must not be reported as a failure.
                    print(
                        "Email sent to Kindle, but not recorded as processed. It will "
                        f"be sent again if it still has the {self._label} label: "
                        f"{gmail_message.subject}: {exc}",
                        file=sys.stderr,
                    )
        finally:
            try:
                imap.logout()
            except Exception:
                pass
        return results

    def _connect_to_gmail_imap(self) -> GmailImapClient:
        try:
            return self._imap_factory(self._imap_server)
        except Exception as exc:
            raise RuntimeError(f"Gmail IMAP connection failed: {exc}") from exc

    def _login_to_gmail_imap(self, imap: GmailImapClient) -> None:
        try:
            status, data = imap.login(self._imap_user, self._imap_password)
        except Exception as exc:
            raise RuntimeError(f"Gmail IMAP login failed: {exc}") from exc
        if status != "OK":
            raise RuntimeError(f"Gmail IMAP login failed: {data}")

    def _select_gmail_label(self, imap: GmailImapClient) -> None:
        try:
            status, data = imap.select(_quote_gmail_mailbox(self._label))
        except Exception as exc:
            raise RuntimeError(f"Gmail IMAP label selection failed: {exc}") from exc
        if status != "OK":
            raise RuntimeError(f"Gmail IMAP label selection failed: {data}")

    def _search_gmail_imap_uids(self, imap: GmailImapClient) -> list[GmailImapUid]:
        try:
            status, data = imap.uid("SEARCH", None, "ALL")
        except Exception as exc:
            raise RuntimeError(f"Gmail IMAP message search failed: {exc}") from exc
        if status != "OK":
            raise RuntimeError(f"Gmail IMAP message search failed: {data}")
        try:
            return [GmailImapUid(uid) for uid in (data[0] or b"").decode().split()]
        except (IndexError, UnicodeDecodeError, TypeError) as exc:
            raise RuntimeError(
                f"Gmail IMAP message search failed: malformed UID response: {exc}"
            ) from exc

    @staticmethod
    def _fetch_gmail_message(
        imap: GmailImapClient, imap_uid: GmailImapUid
    ) -> bytes | None:
        try:
            status, payload = imap.uid("FETCH", imap_uid, "(RFC822)")
        except Exception as exc:
            raise RuntimeError(
                f"Gmail IMAP message fetch failed: UID {imap_uid}: {exc}"
            ) from exc
        if status != "OK":
            raise RuntimeError(
                f"Gmail IMAP message fetch failed: UID {imap_uid}: {payload}"
            )
        try:
            return _first_gmail_rfc822_payload(payload)
        except TypeError as exc:
            raise RuntimeError(
                f"Gmail IMAP message fetch failed: UID {imap_uid}: malformed payload: {exc}"
            ) from exc

    def _mark_gmail_message_labels_processed(
        self, imap: GmailImapClient, imap_uid: GmailImapUid
    ) -> None:
        try:
            add_status, add_data = imap.uid(
                "STORE", imap_uid, "+X-GM-LABELS", f'("{self._processed_label}")'
            )
            remove_status, remove_data = imap.uid(
                "STORE", imap_uid, "-X-GM-LABELS", f'("{self._label}")'
            )
            if add_status != "OK" or remove_status != "OK":
                print(
                    "Gmail IMAP processed-label update failed: "
                    f"UID {imap_uid}: {add_data!r}; {remove_data!r}",
                    file=sys.stderr,
                )
        except Exception as exc:
            # Local processed-message state remains the duplicate-delivery guard.
            print(
                f"Gmail IMAP processed-label update failed: UID {imap_uid}: {exc}",
                file=sys.stderr,
            )


def _first_gmail_rfc822_payload(payload) -> bytes | None:
    for item in payload:
        if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
            return item[1]
    return None


def _quote_gmail_mailbox(mailbox: str) -> str:
    escaped = mailbox.replace('"', '\\"')
    return f'"{escaped}"'


def load_gmail_to_kindle_poller() -> GmailToKindlePoller:
    """Build the Gmail-to-Kindle poller from IMAP and delivery environment variables."""
    return GmailToKindlePoller(
        imap_server=os.getenv("IMAP_SERVER", "imap.gmail.com"),
        imap_user=os.getenv("IMAP_USER", os.getenv("SMTP_USER", "")),
        imap_password=os.getenv("IMAP_PASSWORD", os.getenv("SMTP_PASSWORD", "")),
        label=os.getenv("KINDLE_GMAIL_LABEL", "Kindle"),
        processed_label=os.getenv("KINDLE_PROCESSED_LABEL", "Kindle/Sent"),
        delivery_service=load_kindle_delivery_service(),
    )
