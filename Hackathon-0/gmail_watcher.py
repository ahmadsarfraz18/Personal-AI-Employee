#!/usr/bin/env python3
"""
Gmail Watcher - Monitors Gmail for new emails and creates task files.

Inherits from BaseWatcher. Polls Gmail via IMAP (or Google API) and
converts new emails into standardized task files in Needs_Action/.

Requires:
    - GMAIL_ADDRESS in .env
    - GMAIL_APP_PASSWORD in .env (Google App Password, NOT your login password)
    - IMAP access enabled on the Gmail account

Usage:
    python gmail_watcher.py --vault ./AI_Employee_Vault
"""

import os
import re
import email
import email.message
import imaplib
import logging
from pathlib import Path
from datetime import datetime
from email.header import decode_header
from typing import List, Any, Optional, Dict

from base_watcher import BaseWatcher


class GmailWatcher(BaseWatcher):
    """
    Watches a Gmail inbox for new unread emails.

    Uses IMAP to connect to Gmail, fetches unread messages,
    and creates standardized task files in the vault.
    """

    CHANNEL = "gmail"

    def __init__(
        self,
        vault_path: str,
        gmail_address: str,
        gmail_app_password: str,
        check_interval: int = 120,
        imap_server: str = "imap.gmail.com",
        imap_port: int = 993,
        max_fetch: int = 10,
        label: str = "INBOX",
    ):
        super().__init__(vault_path, check_interval)
        self.gmail_address = gmail_address
        self.gmail_app_password = gmail_app_password
        self.imap_server = imap_server
        self.imap_port = imap_port
        self.max_fetch = max_fetch
        self.label = label
        self._conn: Optional[imaplib.IMAP4_SSL] = None
        self.logger.info(f"GmailWatcher initialized for {self._mask_email(gmail_address)}")

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def _connect(self) -> imaplib.IMAP4_SSL:
        """Establish IMAP connection to Gmail."""
        try:
            conn = imaplib.IMAP4_SSL(self.imap_server, self.imap_port)
            conn.login(self.gmail_address, self.gmail_app_password)
            self.logger.debug("IMAP connection established")
            return conn
        except imaplib.IMAP4.error as e:
            self.logger.error(f"IMAP login failed: {e}")
            raise
        except Exception as e:
            self.logger.error(f"IMAP connection error: {e}")
            raise

    def _disconnect(self) -> None:
        """Close IMAP connection safely."""
        if self._conn:
            try:
                self._conn.logout()
            except Exception:
                pass
            self._conn = None

    # ------------------------------------------------------------------
    # BaseWatcher implementation
    # ------------------------------------------------------------------

    def check_for_updates(self) -> List[Dict]:
        """
        Fetch unread emails from Gmail.

        Returns a list of dicts, each representing one email with keys:
            from, subject, date, body, message_id
        """
        items: List[Dict] = []
        try:
            self._conn = self._connect()
            self._conn.select(self.label, readonly=True)
            status, data = self._conn.search(None, "UNSEEN")
            if status != "OK":
                self.logger.warning(f"IMAP search returned status: {status}")
                return items

            msg_ids = data[0].split()
            if not msg_ids:
                return items

            # Limit fetch count
            msg_ids = msg_ids[-self.max_fetch:]
            self.logger.info(f"Found {len(msg_ids)} unread email(s)")

            for mid in msg_ids:
                try:
                    item = self._fetch_email(mid)
                    if item:
                        items.append(item)
                except Exception as e:
                    self.errors_count += 1
                    self.logger.error(f"Failed to fetch email {mid}: {e}")

        except Exception as e:
            self.errors_count += 1
            self.logger.error(f"Gmail check failed: {e}")
        finally:
            self._disconnect()

        return items

    def create_action_file(self, item: Dict) -> Path:
        """
        Create a standardized task file from an email.

        Uses the unified task format with YAML frontmatter.
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_subject = self._sanitize(item.get("subject", "no_subject"))
        filename = f"GMAIL_{timestamp}_{safe_subject}.md"
        action_path = self.needs_action / filename

        detected_skill = self._detect_skill(item)
        priority = self._detect_priority(item)

        body_text = item.get("body", "").strip()
        # Truncate very long bodies for the task file
        if len(body_text) > 3000:
            body_text = body_text[:3000] + "\n\n... (truncated)"

        content = f"""---
Source: gmail
From: {item.get('from', 'unknown')}
Subject: {item.get('subject', 'No Subject')}
Timestamp: {item.get('date', datetime.now().isoformat())}
Detected_Skill: {detected_skill}
Priority: {priority}
Message_ID: {item.get('message_id', '')}
---

{body_text}
"""
        action_path.write_text(content, encoding="utf-8")
        self.logger.info(f"Created action file: {filename}")
        return action_path

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _fetch_email(self, msg_id: bytes) -> Optional[Dict]:
        """Fetch and parse a single email by IMAP message ID."""
        status, data = self._conn.fetch(msg_id, "(RFC822)")
        if status != "OK" or not data or not data[0]:
            return None

        raw = data[0][1]
        msg = email.message_from_bytes(raw)

        subject = self._decode_header_value(msg.get("Subject", ""))
        from_addr = self._decode_header_value(msg.get("From", ""))
        date_str = msg.get("Date", "")
        message_id = msg.get("Message-ID", "")

        body = self._extract_body(msg)

        return {
            "from": from_addr,
            "subject": subject,
            "date": date_str,
            "body": body,
            "message_id": message_id,
        }

    def _extract_body(self, msg: email.message.Message) -> str:
        """Extract plain-text body from an email message."""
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

    @staticmethod
    def _decode_header_value(value: str) -> str:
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

    @staticmethod
    def _sanitize(text: str) -> str:
        """Create filesystem-safe string."""
        safe = re.sub(r"[^a-zA-Z0-9_\-]", "_", text)
        return safe[:80]

    @staticmethod
    def _mask_email(addr: str) -> str:
        """Mask email for safe logging."""
        if "@" in addr:
            local, domain = addr.split("@", 1)
            return f"{local[:2]}***@{domain}"
        return "***"

    def _detect_skill(self, item: Dict) -> str:
        """Heuristic skill detection from email content."""
        subject = (item.get("subject", "") + " " + item.get("body", "")).lower()
        if any(w in subject for w in ("invoice", "payment", "receipt", "billing")):
            return "Data_Analysis_Skill"
        if any(w in subject for w in ("meeting", "schedule", "calendar", "call")):
            return "Task_Prioritization_Skill"
        if any(w in subject for w in ("report", "summary", "update", "status")):
            return "Reporting_Skill"
        return "Email_Reply_Skill"

    @staticmethod
    def _detect_priority(item: Dict) -> str:
        """Heuristic priority detection."""
        subject = item.get("subject", "").lower()
        if any(w in subject for w in ("urgent", "asap", "critical", "emergency")):
            return "high"
        if any(w in subject for w in ("fyi", "newsletter", "digest", "notification")):
            return "low"
        return "medium"

    def shutdown(self) -> None:
        """Cleanup on stop."""
        self._disconnect()
        super().shutdown()


# ------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------

def main():
    """CLI entry point."""
    import argparse
    from dotenv import load_dotenv

    load_dotenv()

    parser = argparse.ArgumentParser(description="AI Employee Gmail Watcher (Silver Tier)")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--interval", type=int, default=120)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()
    if not vault_path.exists():
        print(f"Error: Vault path does not exist: {vault_path}")
        return 1

    gmail_address = os.getenv("GMAIL_ADDRESS")
    gmail_app_password = os.getenv("GMAIL_APP_PASSWORD")

    if not gmail_address or not gmail_app_password:
        print("Error: GMAIL_ADDRESS and GMAIL_APP_PASSWORD must be set in .env")
        print("See .env.template for configuration details.")
        return 1

    print(f"Gmail Watcher starting for {GmailWatcher._mask_email(gmail_address)}")
    print(f"Vault: {vault_path}")
    print(f"Interval: {args.interval}s")
    print("Press Ctrl+C to stop\n")

    watcher = GmailWatcher(
        vault_path=str(vault_path),
        gmail_address=gmail_address,
        gmail_app_password=gmail_app_password,
        check_interval=args.interval,
    )

    if args.verbose:
        watcher.logger.setLevel(logging.DEBUG)

    try:
        watcher.run()
    except KeyboardInterrupt:
        print("\nGoodbye!")

    return 0


if __name__ == "__main__":
    exit(main())
