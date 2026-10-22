import unittest
from email import policy
from email.parser import Parser
from unittest.mock import patch

from kindle_smtp_sender import KindleSmtpSender


class KindleSmtpSenderTests(unittest.TestCase):
    def test_sends_exact_attachment_through_authenticated_tls_session(self):
        sender = KindleSmtpSender(
            kindle_email="reader@kindle.com",
            smtp_server="smtp.example.com",
            smtp_user="sender@example.com",
            smtp_password="test-password",
        )
        payload = b"\x00\xffPDF bytes"
        with patch("kindle_smtp_sender.smtplib.SMTP") as smtp:
            sender.send_kindle_attachment(
                title="Draft",
                attachment_bytes=payload,
                mime_type=("application", "pdf"),
                extension="pdf",
                filename="Kindle Draft.pdf",
            )
        smtp.assert_called_once_with("smtp.example.com", 587)
        server = smtp.return_value.__enter__.return_value
        self.assertEqual(
            ["starttls", "login", "sendmail"],
            [call[0] for call in server.method_calls],
        )
        server.login.assert_called_once_with("sender@example.com", "test-password")
        server.sendmail.assert_called_once()
        source, destination, raw_message = server.sendmail.call_args.args
        self.assertEqual("sender@example.com", source)
        self.assertEqual("reader@kindle.com", destination)
        message = Parser(policy=policy.default).parsestr(raw_message)
        self.assertEqual(source, message["From"])
        self.assertEqual(destination, message["To"])
        self.assertEqual("Draft", message["Subject"])
        attachments = list(message.iter_attachments())
        self.assertEqual(1, len(attachments))
        self.assertEqual("application/pdf", attachments[0].get_content_type())
        self.assertEqual("Kindle Draft.pdf", attachments[0].get_filename())
        self.assertEqual(payload, attachments[0].get_payload(decode=True))


if __name__ == "__main__":
    unittest.main()
