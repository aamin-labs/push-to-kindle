import contextlib
import imaplib
import io
import os
import shutil
import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch

from gmail_message_parsing import (
    GmailEmailMessageId,
    GmailImapUid,
    parse_gmail_message_for_kindle,
)
from gmail_processed_message_store import GmailProcessedMessageStore
from gmail_to_kindle import GmailMessageFailure, GmailToKindlePoller
from json_dict_store import JsonDictStore
from kindle_delivery import (
    KindleDeliveryService,
    KindlePreviewDelivery,
    KindleSentDelivery,
)


class FakeSmtpSender:
    def __init__(self):
        self.sent = []

    def send_kindle_attachment(
        self,
        *,
        title,
        attachment_bytes,
        mime_type,
        extension,
        filename=None,
    ):
        self.sent.append((title, attachment_bytes, mime_type, extension, filename))


class FakeImap:
    def __init__(self, messages, *, failing_operation=None):
        self.messages = messages
        self.failing_operation = failing_operation
        self.calls = []

    def login(self, user, password):
        self.calls.append(("login", user, password))
        return (
            ("NO", [b"login error"])
            if self.failing_operation == "login"
            else ("OK", [])
        )

    def select(self, mailbox):
        self.calls.append(("select", mailbox))
        return (
            ("NO", [b"select error"])
            if self.failing_operation == "select"
            else ("OK", [])
        )

    def uid(self, command, *args):
        self.calls.append(("uid", command, *args))
        if command == "SEARCH":
            if self.failing_operation == "search":
                return "NO", [b"search error"]
            return "OK", [b" ".join(uid.encode() for uid in self.messages)]
        if command == "FETCH":
            uid = args[0]
            if isinstance(self.messages[uid], Exception):
                raise self.messages[uid]
            if self.messages[uid] is None:
                return "NO", [b"fetch error"]
            return "OK", [(b"1 (RFC822 {1}", self.messages[uid]), b")"]
        if command == "STORE":
            if self.failing_operation == "store":
                return "NO", [b"store error"]
            return "OK", []
        raise AssertionError(f"unexpected uid command: {command}")

    def logout(self):
        self.calls.append(("logout",))
        return "OK", []


def _raw_email(
    *,
    subject="Long read",
    html="<html><body><p>Hello</p><script>bad()</script></body></html>",
    message_id="<msg-1@example.com>",
):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = "Writer <writer@example.com>"
    msg["Date"] = "Sat, 13 Jun 2026 10:00:00 +0000"
    if message_id:
        msg["Message-ID"] = message_id
    msg.set_content("Plain fallback")
    msg.add_alternative(html, subtype="html")
    return msg.as_bytes()


class GmailToKindleTests(unittest.TestCase):
    def test_parse_email_prefers_clean_html_body_and_wraps_metadata(self):
        inbox_email = parse_gmail_message_for_kindle(
            imap_uid=GmailImapUid("101"), raw_message_bytes=_raw_email()
        )

        self.assertEqual(GmailImapUid("101"), inbox_email.imap_uid)
        self.assertEqual(
            GmailEmailMessageId("<msg-1@example.com>"), inbox_email.message_id
        )
        self.assertEqual("Long read", inbox_email.subject)
        self.assertIn("Writer &lt;writer@example.com&gt;", inbox_email.html_body)
        self.assertIn("<p>Hello</p>", inbox_email.html_body)
        self.assertNotIn("<script>", inbox_email.html_body)
        self.assertIn("<title>Long read</title>", inbox_email.html_body)

    def test_poll_sends_labelled_email_as_html_attachment_and_marks_processed(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_imap = FakeImap({"101": _raw_email()})
            smtp = FakeSmtpSender()
            poller = GmailToKindlePoller(
                imap_server="imap.gmail.com",
                imap_user="me@gmail.com",
                imap_password="secret",
                label="Kindle",
                processed_label="Kindle/Sent",
                delivery_service=KindleDeliveryService(None, smtp),
                processed_message_store=GmailProcessedMessageStore(
                    state_path=Path(tmp) / "processed.json",
                    json_store=JsonDictStore(),
                ),
                imap_factory=lambda server: fake_imap,
            )

            results = poller.poll_gmail_label_for_kindle()

            self.assertEqual(1, len(results))
            self.assertIsInstance(results[0], KindleSentDelivery)
            self.assertEqual("html", results[0].kindle_format)
            self.assertEqual(1, len(smtp.sent))
            title, payload, mime_type, extension, _ = smtp.sent[0]
            self.assertEqual("Long read", title)
            self.assertEqual(("text", "html"), mime_type)
            self.assertEqual("html", extension)
            self.assertIn(b"<p>Hello</p>", payload)
            self.assertIn(
                ("uid", "STORE", "101", "+X-GM-LABELS", '("Kindle/Sent")'),
                fake_imap.calls,
            )
            self.assertIn(
                ("uid", "STORE", "101", "-X-GM-LABELS", '("Kindle")'), fake_imap.calls
            )

            # Local state is the duplicate guard if Gmail label mutation is flaky.
            poller = GmailToKindlePoller(
                imap_server="imap.gmail.com",
                imap_user="me@gmail.com",
                imap_password="secret",
                delivery_service=KindleDeliveryService(None, smtp),
                processed_message_store=GmailProcessedMessageStore(
                    state_path=Path(tmp) / "processed.json"
                ),
                imap_factory=lambda server: fake_imap,
            )
            again = poller.poll_gmail_label_for_kindle()
            self.assertEqual([], again)
            self.assertEqual(1, len(smtp.sent))

    def test_smtp_failure_preserves_labels_and_processed_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "processed.json"
            state.write_text('{"existing": "keep"}', encoding="utf-8")
            before = state.read_bytes()
            imap = FakeImap({"101": _raw_email()})
            smtp = FakeSmtpSender()
            poller = GmailToKindlePoller(
                imap_server="imap.gmail.com",
                imap_user="me@gmail.com",
                imap_password="secret",
                delivery_service=KindleDeliveryService(None, smtp),
                processed_message_store=GmailProcessedMessageStore(state_path=state),
                imap_factory=lambda server: imap,
            )
            with patch.object(
                smtp, "send_kindle_attachment", side_effect=RuntimeError("SMTP failed")
            ):
                (failure,) = poller.poll_gmail_label_for_kindle()
            self.assertIsInstance(failure, GmailMessageFailure)
            self.assertEqual("Long read", failure.description)
            self.assertEqual("SMTP failed", str(failure.error))
            self.assertEqual(before, state.read_bytes())
            self.assertFalse(any(call[:2] == ("uid", "STORE") for call in imap.calls))
            self.assertIn(("logout",), imap.calls)

    def poll_with_rejections(self, messages, *, rejected=(), limit=10):
        """Poll with an SMTP server that rejects some subjects."""
        with tempfile.TemporaryDirectory() as tmp:
            imap = FakeImap(messages)
            smtp = FakeSmtpSender()
            accept = smtp.send_kindle_attachment

            def send(*, title, **attachment):
                if title in rejected:
                    raise RuntimeError("rejected")
                accept(title=title, **attachment)

            smtp.send_kindle_attachment = send
            poller = GmailToKindlePoller(
                imap_server="imap.gmail.com",
                imap_user="me@gmail.com",
                imap_password="secret",
                delivery_service=KindleDeliveryService(None, smtp),
                processed_message_store=GmailProcessedMessageStore(
                    state_path=Path(tmp) / "processed.json"
                ),
                imap_factory=lambda server: imap,
            )
            results = poller.poll_gmail_label_for_kindle(limit=limit)
        relabelled = {call[2] for call in imap.calls if call[:2] == ("uid", "STORE")}
        return results, [sent[0] for sent in smtp.sent], relabelled

    def test_bad_messages_do_not_stop_later_ones(self):
        messages = {
            "101": _raw_email(subject="Unreadable", message_id="<1>"),
            "102": _raw_email(subject="Rejected", message_id="<2>"),
            "103": _raw_email(subject="Good", message_id="<3>"),
        }

        def parse(*, imap_uid, raw_message_bytes):
            if imap_uid == "101":
                raise ValueError("bad message")
            return parse_gmail_message_for_kindle(
                imap_uid=imap_uid, raw_message_bytes=raw_message_bytes
            )

        with patch("gmail_to_kindle.parse_gmail_message_for_kindle", parse):
            results, sent, relabelled = self.poll_with_rejections(
                messages, rejected={"Rejected"}, limit=2
            )

        self.assertEqual(
            ["UID 101", "Rejected"], [failure.description for failure in results[:2]]
        )
        self.assertIsInstance(results[2], KindleSentDelivery)
        self.assertEqual(["Good"], sent)
        self.assertEqual({"103"}, relabelled)

    def test_failed_deliveries_count_towards_the_limit(self):
        # Otherwise an SMTP outage would retry every labelled message in one poll.
        messages = {
            str(uid): _raw_email(subject="Rejected", message_id=f"<{uid}>")
            for uid in range(5)
        }
        results, _, _ = self.poll_with_rejections(
            messages, rejected={"Rejected"}, limit=2
        )
        self.assertEqual(2, len(results))

    def test_failed_fetch_does_not_stop_other_messages(self):
        results, sent, relabelled = self.poll_with_rejections(
            {
                "1": _raw_email(subject="First", message_id="<1>"),
                "2": None,
                "3": _raw_email(subject="Third", message_id="<3>"),
            }
        )
        self.assertEqual(["First", "Third"], sent)
        self.assertEqual({"1", "3"}, relabelled)
        self.assertEqual(3, len(results))
        self.assertIsInstance(results[1], GmailMessageFailure)
        self.assertEqual("UID 2", results[1].description)
        self.assertRegex(
            str(results[1].error), "^Gmail IMAP message fetch failed: UID 2:"
        )

    def test_lost_connection_stops_the_poll_but_keeps_earlier_results(self):
        for error in (imaplib.IMAP4.abort("socket error"), OSError("broken pipe")):
            with self.subTest(type(error).__name__):
                results, sent, _ = self.poll_with_rejections(
                    {
                        "1": _raw_email(subject="First", message_id="<1>"),
                        "2": error,
                        "3": _raw_email(subject="Third", message_id="<3>"),
                    }
                )
                self.assertIsInstance(results[0], KindleSentDelivery)
                self.assertIsInstance(results[1], GmailMessageFailure)
                self.assertEqual(2, len(results))
                self.assertEqual(["First"], sent)

    def test_unrecorded_send_is_reported_as_sent_and_does_not_stop_later_ones(self):
        stderr = io.StringIO()
        with (
            patch.object(
                GmailProcessedMessageStore,
                "record_processed_gmail_message",
                side_effect=OSError("disk full"),
            ),
            contextlib.redirect_stderr(stderr),
        ):
            results, sent, relabelled = self.poll_with_rejections(
                {
                    "1": _raw_email(subject="First", message_id="<1>"),
                    "2": _raw_email(subject="Second", message_id="<2>"),
                }
            )
        self.assertEqual(["First", "Second"], sent)
        self.assertEqual({"1", "2"}, relabelled)
        self.assertTrue(all(isinstance(r, KindleSentDelivery) for r in results))
        self.assertIn("not recorded as processed", stderr.getvalue())
        self.assertIn("First: disk full", stderr.getvalue())

    def test_raw_non_ascii_subject_is_readable(self):
        message = parse_gmail_message_for_kindle(
            imap_uid=GmailImapUid("101"),
            raw_message_bytes="Subject: Café news\r\n\r\nHello".encode(),
        )
        self.assertEqual("Café news", message.subject)

    def test_failed_label_updates_still_persist_duplicate_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "processed.json"
            imap = FakeImap({"101": _raw_email()}, failing_operation="store")
            smtp = FakeSmtpSender()
            for _ in range(2):
                poller = GmailToKindlePoller(
                    imap_server="imap.gmail.com",
                    imap_user="me@gmail.com",
                    imap_password="secret",
                    delivery_service=KindleDeliveryService(None, smtp),
                    processed_message_store=GmailProcessedMessageStore(
                        state_path=state
                    ),
                    imap_factory=lambda server: imap,
                )
                with patch("gmail_to_kindle.sys.stderr"):
                    poller.poll_gmail_label_for_kindle()
            self.assertEqual(1, len(smtp.sent))
            self.assertTrue(any(call[:2] == ("uid", "STORE") for call in imap.calls))

    def test_processed_tracking_falls_back_to_typed_imap_uid(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = GmailProcessedMessageStore(state_path=Path(tmp) / "processed.json")
            imap_uid = GmailImapUid("101")

            store.record_processed_gmail_message(
                message_id=None, imap_uid=imap_uid, subject="No Message-ID"
            )

            self.assertTrue(
                store.has_processed_gmail_message(message_id=None, imap_uid=imap_uid)
            )

    def test_imap_failures_have_operation_specific_prefixes(self):
        expected_prefixes = {
            "login": "Gmail IMAP login failed:",
            "select": "Gmail IMAP label selection failed:",
            "search": "Gmail IMAP message search failed:",
        }
        for operation, prefix in expected_prefixes.items():
            with self.subTest(operation=operation):
                fake_imap = FakeImap({"101": _raw_email()}, failing_operation=operation)
                poller = GmailToKindlePoller(
                    imap_server="imap.gmail.com",
                    imap_user="me@gmail.com",
                    imap_password="secret",
                    delivery_service=KindleDeliveryService(None, FakeSmtpSender()),
                    imap_factory=lambda server: fake_imap,
                )

                with self.assertRaisesRegex(RuntimeError, f"^{prefix}"):
                    poller.poll_gmail_label_for_kindle()

    def test_same_subject_previews_are_distinct_within_and_between_polls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "previews"
            state = Path(tmp) / "processed.json"
            fake_imap = FakeImap(
                {
                    "101": _raw_email(
                        subject="Same", html="<p>First</p>", message_id="<1>"
                    ),
                    "102": _raw_email(
                        subject="Same", html="<p>Second</p>", message_id="<2>"
                    ),
                }
            )
            smtp = FakeSmtpSender()
            poller = GmailToKindlePoller(
                imap_server="imap.gmail.com",
                imap_user="me@gmail.com",
                imap_password="secret",
                delivery_service=KindleDeliveryService(None, smtp),
                processed_message_store=GmailProcessedMessageStore(state_path=state),
                imap_factory=lambda server: fake_imap,
            )
            first = poller.poll_gmail_label_for_kindle(
                dry_run=True, preview_directory=root
            )
            again = poller.poll_gmail_label_for_kindle(
                dry_run=True, preview_directory=root
            )

            paths = [result.preview_path for result in first + again]
            self.assertEqual(4, len(set(paths)))
            self.assertEqual(first[0].preview_path.parent, first[1].preview_path.parent)
            self.assertNotEqual(
                first[0].preview_path.parent, again[0].preview_path.parent
            )
            for path in paths:
                self.assertEqual(root.resolve(), path.parent.parent)
            self.assertIn("<p>First</p>", paths[0].read_text(encoding="utf-8"))
            self.assertIn("<p>Second</p>", paths[1].read_text(encoding="utf-8"))
            self.assertFalse(state.exists())
            self.assertEqual([], smtp.sent)
            self.assertFalse(
                any(call[:2] == ("uid", "STORE") for call in fake_imap.calls)
            )

    def test_poll_dry_run_writes_preview_without_sending_or_marking_processed(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_imap = FakeImap({"101": _raw_email(subject="Preview")})
            smtp = FakeSmtpSender()
            poller = GmailToKindlePoller(
                imap_server="imap.gmail.com",
                imap_user="me@gmail.com",
                imap_password="secret",
                delivery_service=KindleDeliveryService(None, smtp),
                processed_message_store=GmailProcessedMessageStore(
                    state_path=Path(tmp) / "processed.json"
                ),
                imap_factory=lambda server: fake_imap,
            )
            cwd = Path.cwd()
            try:
                # contextlib.chdir requires Python 3.11; this suite supports 3.10.
                os.chdir(tmp)
                results = poller.poll_gmail_label_for_kindle(dry_run=True)
            finally:
                os.chdir(cwd)

            self.addCleanup(shutil.rmtree, results[0].preview_path.parent)
            self.assertIsInstance(results[0], KindlePreviewDelivery)
            self.assertEqual("html", results[0].preview_format)
            self.assertTrue(results[0].preview_path.exists())
            self.assertEqual(
                Path(tempfile.gettempdir()).resolve(),
                results[0].preview_path.parent.parent,
            )
            self.assertFalse((Path(tmp) / "Preview.html").exists())
            self.assertEqual([], smtp.sent)
            self.assertNotIn(
                ("uid", "STORE", "101", "+X-GM-LABELS", '("Kindle/Sent")'),
                fake_imap.calls,
            )


if __name__ == "__main__":
    unittest.main()
