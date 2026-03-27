#!/usr/bin/env python3
"""
Email Skill Implementation.

Provides email sending and reading capabilities via Gmail.
"""

import os
import smtplib
import imaplib
import email
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime

from error_handler import retry_with_backoff, FailureCategory, handle_failure, ActionQueue
from audit_logger import AuditLogger


class EmailSkill:
    """Skill for sending and receiving emails via Gmail."""

    def __init__(self, vault_path: str = "./AI_Employee_Vault"):
        self.vault_path = Path(vault_path)
        self.gmail_address = os.getenv("GMAIL_ADDRESS")
        self.gmail_app_password = os.getenv("GMAIL_APP_PASSWORD")
        self.smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.imap_server = os.getenv("IMAP_SERVER", "imap.gmail.com")
        self.audit_logger = AuditLogger(vault_path)
        self.action_queue = ActionQueue(vault_path)

    @retry_with_backoff(max_retries=3, base_delay=1.0)
    def send_email(
        self,
        to: str,
        subject: str,
        body: str,
        html: bool = False,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        attachments: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Send an email via Gmail.

        Args:
            to: Recipient email address
            subject: Email subject
            body: Email body
            html: If True, body is HTML
            cc: CC recipients
            bcc: BCC recipients
            attachments: List of file paths to attach

        Returns:
            Dict with success status and message ID
        """
        msg = MIMEMultipart('alternative')
        msg['From'] = self.gmail_address
        msg['To'] = to
        msg['Subject'] = subject
        msg['Date'] = email.utils.formatdate()

        if cc:
            msg['Cc'] = ', '.join(cc)
        if bcc:
            msg['Bcc'] = ', '.join(bcc)

        # Add body
        if html:
            msg.attach(MIMEText(body, 'html'))
        else:
            msg.attach(MIMEText(body, 'plain'))

        # Add attachments
        if attachments:
            for filepath in attachments:
                self._add_attachment(msg, filepath)

        # Send email
        try:
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.gmail_address, self.gmail_app_password)

                recipients = [to]
                if cc:
                    recipients.extend(cc)
                if bcc:
                    recipients.extend(bcc)

                server.sendmail(self.gmail_address, recipients, msg.as_string())

            self.audit_logger.log_action(
                action="send_email",
                actor="Email_Agent",
                actor_type="ai_agent",
                parameters={"to": to, "subject": subject, "attachments": len(attachments or [])},
                result="success",
                source="gmail",
            )

            return {"success": True, "message": "Email sent successfully"}

        except Exception as e:
            failure_type = FailureCategory.categorize(exception=e)

            # Try graceful degradation
            handle_failure(
                failure_type,
                {
                    "action_type": "send_email",
                    "parameters": {"to": to, "subject": subject},
                    "vault_path": str(self.vault_path),
                    "error": str(e),
                },
                action_queue=self.action_queue,
            )

            self.audit_logger.log_error("send_email", "Email_Agent", e, {"to": to})

            return {"success": False, "error": str(e), "failure_type": failure_type.value}

    def _add_attachment(self, msg: MIMEMultipart, filepath: str) -> None:
        """Add an attachment to the email."""
        try:
            with open(filepath, 'rb') as f:
                part = MIMEBase('application', 'octet-stream')
                part.set_payload(f.read())

            encoders.encode_base64(part)
            filename = Path(filepath).name
            part.add_header('Content-Disposition', f'attachment; filename={filename}')
            msg.attach(part)
        except Exception as e:
            print(f"Failed to add attachment {filepath}: {e}")

    def read_emails(
        self,
        folder: str = "INBOX",
        unread_only: bool = False,
        limit: int = 10,
        since: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Read emails from Gmail.

        Args:
            folder: Folder to read from
            unread_only: Only read unread emails
            limit: Maximum number of emails
            since: Only fetch emails since this date (YYYY-MM-DD)

        Returns:
            List of email dicts
        """
        emails = []

        try:
            with imaplib.IMAP4_SSL(self.imap_server) as server:
                server.login(self.gmail_address, self.gmail_app_password)
                server.select(folder)

                search_criteria = []
                if unread_only:
                    search_criteria.append("UNSEEN")
                if since:
                    search_criteria.append(f"SINCE {since}")

                if not search_criteria:
                    search_criteria.append("ALL")

                status, data = server.search(None, *search_criteria)
                if status != "OK":
                    return emails

                msg_ids = data[0].split()
                msg_ids = msg_ids[-limit:]

                for msg_id in msg_ids:
                    email_data = self._fetch_email(server, msg_id)
                    if email_data:
                        emails.append(email_data)

            self.audit_logger.log_action(
                action="read_emails",
                actor="Email_Agent",
                actor_type="ai_agent",
                parameters={"folder": folder, "count": len(emails)},
                result="success",
                source="gmail",
            )

        except Exception as e:
            self.audit_logger.log_error("read_emails", "Email_Agent", e)

        return emails

    def _fetch_email(self, server, msg_id: bytes) -> Optional[Dict[str, Any]]:
        """Fetch and parse a single email."""
        try:
            status, data = server.fetch(msg_id, "(RFC822)")
            if status != "OK":
                return None

            msg = email.message_from_bytes(data[0][1])

            return {
                "subject": msg.get("Subject", ""),
                "from": msg.get("From", ""),
                "date": msg.get("Date", ""),
                "body": self._extract_body(msg),
            }
        except Exception:
            return None

    def _extract_body(self, msg: email.message.Message) -> str:
        """Extract plain text body from email."""
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    payload = part.get_payload(decode=True)
                    if payload:
                        return payload.decode(part.get_content_charset() or "utf-8")
        else:
            payload = msg.get_payload(decode=True)
            if payload:
                return payload.decode(msg.get_content_charset() or "utf-8")
        return ""


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Email Skill Test")
    parser.add_argument("--to", type=str, required=True)
    parser.add_argument("--subject", type=str, required=True)
    parser.add_argument("--body", type=str, required=True)
    args = parser.parse_args()

    skill = EmailSkill()
    result = skill.send_email(args.to, args.subject, args.body)
    print(result)