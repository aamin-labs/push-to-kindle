"""SMTP adapter for sending Personal Documents attachments to Kindle."""

from __future__ import annotations

import smtplib
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from kindle_filename import sanitize_kindle_filename


class KindleSmtpSender:
    """Send file attachments to a Kindle address through authenticated SMTP."""

    def __init__(
        self,
        *,
        kindle_email: str,
        smtp_server: str | None,
        smtp_port: int = 587,
        smtp_user: str | None = None,
        smtp_password: str | None = None,
    ):
        self.kindle_email = kindle_email
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.smtp_user = smtp_user
        self.smtp_password = smtp_password

    def send_kindle_attachment(
        self,
        *,
        title: str,
        attachment_bytes: bytes,
        mime_type: tuple[str, str],
        extension: str,
        filename: str | None = None,
    ) -> None:
        """Send one named attachment to the configured Kindle email address."""
        if not self.kindle_email:
            raise RuntimeError("Kindle SMTP configuration missing: KINDLE_EMAIL")
        if not (self.smtp_server and self.smtp_user and self.smtp_password):
            raise RuntimeError(
                "Kindle SMTP configuration missing: SMTP_SERVER, SMTP_USER, and SMTP_PASSWORD"
            )

        message = MIMEMultipart()
        message["From"] = self.smtp_user
        message["To"] = self.kindle_email
        message["Subject"] = title
        message.attach(MIMEText("Sent via push-to-kindle.", "plain"))

        attachment = MIMEBase(*mime_type)
        attachment.set_payload(attachment_bytes)
        encoders.encode_base64(attachment)
        attachment_filename = (
            filename or f"{sanitize_kindle_filename(title)}.{extension}"
        )
        attachment.add_header(
            "Content-Disposition", "attachment", filename=attachment_filename
        )
        message.attach(attachment)

        with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
            server.starttls()
            server.login(self.smtp_user, self.smtp_password)
            server.sendmail(self.smtp_user, self.kindle_email, message.as_string())

        print(
            f"Sent from: {self.smtp_user}  →  make sure this is on your Kindle approved list"
        )
