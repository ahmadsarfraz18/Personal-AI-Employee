#!/usr/bin/env python3
"""
Gmail Watcher - Continuously monitors Gmail for new emails.

This script runs as a continuous daemon that:
1. Polls Gmail at regular intervals
2. Creates task files for new emails
3. Logs all actions to the vault
4. Integrates with the orchestrator

Usage:
    python watch_gmail.py --vault ./AI_Employee_Vault
    python watch_gmail.py --vault ./AI_Employee_Vault --live
"""

import os
import sys
import time
import signal
import logging
import argparse
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from skills.gmail_reader_skill import GmailReaderSkill
from skills.task_logger_skill import TaskLoggerSkill


class GmailWatcher:
    """
    Continuous Gmail watcher that creates task files for new emails.
    """

    def __init__(
        self,
        vault_path: str,
        interval: int = 120,
        max_emails: int = 10,
        dry_run: bool = True,
    ):
        self.vault_path = Path(vault_path)
        self.interval = interval
        self.max_emails = max_emails
        self.dry_run = dry_run
        self.is_running = False

        # Initialize skills
        self.email_skill = GmailReaderSkill(vault_path=str(self.vault_path))
        self.logger_skill = TaskLoggerSkill(vault_path=str(self.vault_path))

        # Setup logging
        self.logger = self._setup_logging()

        # State
        self.processed_ids: set = set()
        self.emails_processed = 0

    def _setup_logging(self) -> logging.Logger:
        """Setup logging to both console and file."""
        logger = logging.getLogger("GmailWatcher")
        logger.setLevel(logging.INFO)

        if not logger.handlers:
            # Console handler
            console = logging.StreamHandler()
            console.setLevel(logging.INFO)
            formatter = logging.Formatter(
                "%(asctime)s - %(levelname)s - %(message)s"
            )
            console.setFormatter(formatter)
            logger.addHandler(console)

            # File handler
            log_dir = self.vault_path / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(
                log_dir / f"watch_gmail_{datetime.now().strftime('%Y%m%d')}.log"
            )
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)

        return logger

    def check_for_new_emails(self) -> List[Dict[str, Any]]:
        """Check for new unread emails."""
        try:
            emails = self.email_skill.read_unread_emails(
                max_results=self.max_emails,
                query="is:unread"
            )

            # Filter out already processed emails
            new_emails = []
            for email in emails:
                msg_id = email.get('id', '')
                if msg_id and msg_id not in self.processed_ids:
                    new_emails.append(email)
                    self.processed_ids.add(msg_id)

            if new_emails:
                self.logger.info(f"Found {len(new_emails)} new email(s)")

            return new_emails

        except Exception as e:
            self.logger.error(f"Error checking emails: {e}")
            return []

    def create_task_file(self, email: Dict[str, Any]) -> Path:
        """Create a task file from an email."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        subject = email.get('subject', 'no_subject')
        safe_subject = "".join(c if c.isalnum() or c in '-_' else '_' for c in subject)[:60]

        filename = f"GMAIL_{timestamp}_{safe_subject}.md"
        needs_action = self.vault_path / "Needs_Action"
        needs_action.mkdir(parents=True, exist_ok=True)
        action_path = needs_action / filename

        # Determine skill based on content
        body = email.get('body', '').lower()
        subject_lower = email.get('subject', '').lower()

        skill = "Email_Reply_Skill"
        priority = "medium"

        if any(w in subject_lower + body for w in ['invoice', 'payment', 'billing']):
            skill = "Data_Analysis_Skill"
        elif any(w in subject_lower + body for w in ['meeting', 'schedule', 'calendar']):
            skill = "Task_Prioritization_Skill"
        elif any(w in subject_lower + body for w in ['report', 'summary', 'update']):
            skill = "Reporting_Skill"

        if any(w in subject_lower for w in ['urgent', 'asap', 'critical']):
            priority = "high"

        # Build content
        content = f"""---
Source: gmail
From: {email.get('from', 'Unknown')}
Subject: {email.get('subject', 'No Subject')}
Timestamp: {email.get('date', datetime.now().isoformat())}
Detected_Skill: {skill}
Priority: {priority}
Message_ID: {email.get('id', '')}
Type: email
---

{email.get('body', '')[:3000]}
"""

        action_path.write_text(content, encoding='utf-8')
        self.logger.info(f"Created task file: {filename}")

        return action_path

    def process_emails(self) -> int:
        """Process new emails and create task files."""
        emails = self.check_for_new_emails()
        processed = 0

        for email in emails:
            try:
                task_file = self.create_task_file(email)

                # Log event
                self.logger_skill.log_event(
                    event_type="email_received",
                    source="gmail",
                    details={
                        "from": email.get('from'),
                        "subject": email.get('subject'),
                        "task_file": str(task_file),
                    }
                )

                # Mark as read if not dry run
                if not self.dry_run and email.get('id'):
                    self.email_skill.mark_as_read(email['id'])

                processed += 1
                self.emails_processed += 1

            except Exception as e:
                self.logger.error(f"Failed to process email: {e}")

        return processed

    def run(self) -> None:
        """Run the watcher loop."""
        self.is_running = True
        self.logger.info(f"Starting Gmail Watcher (interval: {self.interval}s, dry_run: {self.dry_run})")

        # Setup signal handlers
        def signal_handler(signum, frame):
            self.logger.info("Received shutdown signal")
            self.is_running = False

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        try:
            while self.is_running:
                cycle_start = time.time()

                try:
                    processed = self.process_emails()
                    if processed > 0:
                        self.logger.info(f"Processed {processed} email(s)")
                except Exception as e:
                    self.logger.error(f"Error in cycle: {e}")

                # Calculate sleep time
                elapsed = time.time() - cycle_start
                sleep_time = max(0, self.interval - elapsed)

                if sleep_time > 0 and self.is_running:
                    time.sleep(sleep_time)

        except KeyboardInterrupt:
            self.logger.info("Interrupted")
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        """Clean shutdown."""
        self.is_running = False
        self.logger.info(f"Gmail Watcher stopped. Processed {self.emails_processed} email(s) total")


def main():
    from dotenv import load_dotenv
    load_dotenv()

    parser = argparse.ArgumentParser(description="Gmail Watcher")
    parser.add_argument("--vault", default=os.getenv("VAULT_PATH", "./AI_Employee_Vault"))
    parser.add_argument("--interval", type=int, default=120)
    parser.add_argument("--max", type=int, default=10, help="Max emails per check")
    parser.add_argument("--live", action="store_true", help="Live mode (mark emails as read)")
    parser.add_argument("--once", action="store_true", help="Run once and exit")
    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()
    if not vault_path.exists():
        print(f"Error: Vault path does not exist: {vault_path}")
        return 1

    dry_run = not args.live

    watcher = GmailWatcher(
        vault_path=str(vault_path),
        interval=args.interval,
        max_emails=args.max,
        dry_run=dry_run,
    )

    print(f"Gmail Watcher")
    print(f"  Vault: {vault_path}")
    print(f"  Interval: {args.interval}s")
    print(f"  Mode: {'Dry Run' if dry_run else 'LIVE'}")
    print()

    if args.once:
        processed = watcher.process_emails()
        print(f"Processed {processed} email(s)")
    else:
        watcher.run()

    return 0


if __name__ == "__main__":
    sys.exit(main())
