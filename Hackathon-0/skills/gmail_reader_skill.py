#!/usr/bin/env python3
"""
Gmail Reader Skill - Reads unread Gmail messages using Google API or IMAP.

This skill provides the ability to:
- Fetch unread emails from Gmail
- Parse email content (subject, sender, body)
- Mark emails as read
- Return structured email data for processing

Supports both IMAP (app password) and Google API OAuth2 authentication.
"""

import os
import re
import email
import email.message
import imaplib
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Any
from email.header import decode_header

try:
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    GOOGLE_API_AVAILABLE = True
except ImportError:
    GOOGLE_API_AVAILABLE = False


class GmailReaderSkill:
    """
    Skill for reading Gmail messages.

    Supports two authentication methods:
    1. IMAP (using Google App Password) - simpler setup
    2. Google API OAuth2 - more secure, requires setup

    Usage:
        skill = GmailReaderSkill()
        emails = skill.read_unread_emails(max_results=10)
        for email in emails:
            print(f"From: {email['from']}")
            print(f"Subject: {email['subject']}")
    """

    def __init__(
        self,
        credentials_path: Optional[str] = None,
        token_path: Optional[str] = None,
        vault_path: str = "./AI_Employee_Vault",
    ):
        """
        Initialize Gmail Reader Skill.

        Args:
            credentials_path: Path to Google OAuth2 credentials.json (for API mode)
            token_path: Path to token.json (for API mode)
            vault_path: Path to AI Employee Vault
        """
        self.vault_path = Path(vault_path)
        self.credentials_path = credentials_path or os.getenv("GMAIL_CREDENTIALS_PATH")
        self.token_path = token_path or os.getenv("GMAIL_TOKEN_PATH")

        # IMAP credentials
        self.gmail_address = os.getenv("GMAIL_ADDRESS")
        self.gmail_app_password = os.getenv("GMAIL_APP_PASSWORD")

        # Settings
        self.max_results = int(os.getenv("GMAIL_MAX_RESULTS", "10"))
        self.label = os.getenv("GMAIL_LABEL", "INBOX")

        # Logging
        self.logger = logging.getLogger("GmailReaderSkill")
        self._setup_logging()

        # State
        self._service = None

    def _setup_logging(self) -> None:
        """Configure logging to vault logs folder."""
        if not self.logger.handlers:
            self.logger.setLevel(logging.INFO)
            log_dir = self.vault_path / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            handler = logging.FileHandler(
                log_dir / f"gmail_skill_{datetime.now().strftime('%Y%m%d')}.log"
            )
            handler.setFormatter(logging.Formatter(
                "%(asctime)s - %(levelname)s - %(message)s"
            ))
            self.logger.addHandler(handler)

    @property
    def service(self):
        """Lazy-load Google API service."""
        if self._service is None and GOOGLE_API_AVAILABLE:
            self._service = self._build_service()
        return self._service

    def _build_service(self):
        """Build Google API service."""
        if not GOOGLE_API_AVAILABLE:
            raise RuntimeError("Google API client not available")

        if not self.token_path or not Path(self.token_path).exists():
            self.logger.warning("No token.json found, falling back to IMAP")
            return None

        try:
            creds = Credentials.from_authorized_user_file(self.token_path)
            service = build('gmail', 'v1', credentials=creds)
            self.logger.info("Google API service initialized")
            return service
        except Exception as e:
            self.logger.error(f"Failed to build Google service: {e}")
            return None

    def read_unread_emails(
        self,
        max_results: Optional[int] = None,
        query: str = "is:unread",
    ) -> List[Dict[str, Any]]:
        """
        Read unread emails from Gmail.

        Args:
            max_results: Maximum number of emails to fetch
            query: Gmail search query

        Returns:
            List of email dictionaries with keys: id, from, subject, date, body, snippet
        """
        max_results = max_results or self.max_results
        emails = []

        # Try Google API first, fall back to IMAP
        if self.service:
            emails = self._read_via_api(max_results, query)
        elif self.gmail_address and self.gmail_app_password:
            emails = self._read_via_imap(max_results)
        else:
            self.logger.error("No Gmail credentials configured")
            self.logger.info("Configure either: (1) GMAIL_CREDENTIALS_PATH + GMAIL_TOKEN_PATH, or (2) GMAIL_ADDRESS + GMAIL_APP_PASSWORD")

        # Log the action
        self._log_action("read_emails", {"count": len(emails), "query": query})

        return emails

    def _read_via_api(self, max_results: int, query: str) -> List[Dict]:
        """Read emails using Google Gmail API."""
        try:
            results = self.service.users().messages().list(
                userId='me',
                q=query,
                maxResults=max_results
            ).execute()

            messages = results.get('messages', [])
            emails = []

            for msg in messages:
                msg_data = self.service.users().messages().get(
                    userId='me',
                    id=msg['id'],
                    format='full'
                ).execute()

                email_data = self._parse_gmail_message(msg_data)
                if email_data:
                    emails.append(email_data)

            self.logger.info(f"Read {len(emails)} emails via Google API")
            return emails

        except Exception as e:
            self.logger.error(f"Google API error: {e}")
            return []

    def _read_via_imap(self, max_results: int) -> List[Dict]:
        """Read emails using IMAP."""
        emails = []
        try:
            conn = imaplib.IMAP4_SSL("imap.gmail.com", 993)
            conn.login(self.gmail_address, self.gmail_app_password)
            conn.select(self.label, readonly=True)

            status, data = conn.search(None, "UNSEEN")
            if status != "OK":
                return emails

            msg_ids = data[0].split()[-max_results:]

            for mid in msg_ids:
                try:
                    status, data = conn.fetch(mid, "(RFC822)")
                    if status == "OK" and data and data[0]:
                        msg = email.message_from_bytes(data[0][1])
                        email_data = self._parse_imap_message(msg)
                        if email_data:
                            emails.append(email_data)
                except Exception as e:
                    self.logger.error(f"Failed to fetch email {mid}: {e}")

            conn.logout()
            self.logger.info(f"Read {len(emails)} emails via IMAP")

        except Exception as e:
            self.logger.error(f"IMAP error: {e}")

        return emails

    def _parse_gmail_message(self, msg_data: Dict) -> Optional[Dict]:
        """Parse Google API message response."""
        try:
            headers = msg_data.get('payload', {}).get('headers', [])
            header_dict = {h['name'].lower(): h['value'] for h in headers}

            body = ""
            payload = msg_data.get('payload', {})
            if 'parts' in payload:
                for part in payload['parts']:
                    if part.get('mimeType') == 'text/plain':
                        data = part.get('body', {}).get('data', '')
                        if data:
                            import base64
                            body = base64.urlsafe_b64decode(data).decode('utf-8', errors='replace')
                            break

            return {
                'id': msg_data.get('id'),
                'from': header_dict.get('from', 'Unknown'),
                'to': header_dict.get('to', ''),
                'subject': header_dict.get('subject', 'No Subject'),
                'date': header_dict.get('date', ''),
                'body': body,
                'snippet': msg_data.get('snippet', ''),
            }
        except Exception as e:
            self.logger.error(f"Failed to parse Gmail message: {e}")
            return None

    def _parse_imap_message(self, msg: email.message.Message) -> Optional[Dict]:
        """Parse IMAP message."""
        try:
            subject = self._decode_header_value(msg.get("Subject", ""))
            from_addr = self._decode_header_value(msg.get("From", ""))
            date_str = msg.get("Date", "")
            body = self._extract_body(msg)

            return {
                'id': msg.get("Message-ID", ""),
                'from': from_addr,
                'subject': subject,
                'date': date_str,
                'body': body,
                'snippet': body[:200] if body else "",
            }
        except Exception as e:
            self.logger.error(f"Failed to parse IMAP message: {e}")
            return None

    def _extract_body(self, msg: email.message.Message) -> str:
        """Extract plain text body from email."""
        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                disposition = str(part.get("Content-Disposition", ""))
                if content_type == "text/plain" and "attachment" not in disposition:
                    payload = part.get_payload(decode=True)
                    if payload:
                        charset = part.get_content_charset() or "utf-8"
                        return payload.decode(charset, errors="replace")
        else:
            payload = msg.get_payload(decode=True)
            if payload:
                charset = msg.get_content_charset() or "utf-8"
                return payload.decode(charset, errors="replace")
        return ""

    def _decode_header_value(self, value: str) -> str:
        """Decode RFC-2047 encoded header values."""
        if not value:
            return ""
        parts = decode_header(value)
        decoded = []
        for part, charset in parts:
            if isinstance(part, bytes):
                decoded.append(part.decode(charset or "utf-8", errors="replace"))
            else:
                decoded.append(str(part))
        return " ".join(decoded)

    def mark_as_read(self, message_id: str) -> bool:
        """Mark an email as read."""
        try:
            if self.service:
                self.service.users().messages().modify(
                    userId='me',
                    id=message_id,
                    body={'removeLabelIds': ['UNREAD']}
                ).execute()
                self._log_action("mark_read", {"message_id": message_id})
                return True
            elif self.gmail_address and self.gmail_app_password:
                # IMAP approach - just disconnect without marking
                self.logger.warning("IMAP mode: Cannot mark as read without modifying")
                return False
        except Exception as e:
            self.logger.error(f"Failed to mark as read: {e}")
            return False
        return False

    def get_email_by_id(self, message_id: str) -> Optional[Dict]:
        """Get a specific email by ID."""
        try:
            if self.service:
                msg = self.service.users().messages().get(
                    userId='me',
                    id=message_id,
                    format='full'
                ).execute()
                return self._parse_gmail_message(msg)
        except Exception as e:
            self.logger.error(f"Failed to get email: {e}")
        return None

    def search_emails(self, query: str, max_results: int = 10) -> List[Dict]:
        """Search emails with custom query."""
        return self.read_unread_emails(max_results=max_results, query=query)

    def _log_action(self, action: str, details: Dict) -> None:
        """Log action to vault logs."""
        try:
            log_file = self.vault_path / "logs" / "gmail_skill_actions.json"
            logs = []

            if log_file.exists():
                with open(log_file, 'r') as f:
                    logs = json.load(f)

            logs.append({
                "timestamp": datetime.now().isoformat(),
                "action": action,
                "details": details,
            })

            with open(log_file, 'w') as f:
                json.dump(logs, f, indent=2)

        except Exception as e:
            self.logger.error(f"Failed to log action: {e}")

    def get_stats(self) -> Dict:
        """Get skill statistics."""
        return {
            "skill": "GmailReaderSkill",
            "auth_method": "api" if self.service else ("imap" if self.gmail_address else "none"),
            "configured": bool(self.service or (self.gmail_address and self.gmail_app_password)),
        }


# CLI for standalone testing
def main():
    import argparse

    parser = argparse.ArgumentParser(description="Gmail Reader Skill")
    parser.add_argument("--vault", default="./AI_Employee_Vault", help="Vault path")
    parser.add_argument("--max", type=int, default=5, help="Max emails")
    parser.add_argument("--query", default="is:unread", help="Search query")
    args = parser.parse_args()

    skill = GmailReaderSkill(vault_path=args.vault)
    emails = skill.read_unread_emails(max_results=args.max, query=args.query)

    print(f"\nFound {len(emails)} unread emails:\n")
    for i, email in enumerate(emails, 1):
        print(f"{i}. From: {email['from']}")
        print(f"   Subject: {email['subject']}")
        print(f"   Preview: {email.get('snippet', email['body'][:100])}...")
        print()

    return 0


if __name__ == "__main__":
    exit(main())
