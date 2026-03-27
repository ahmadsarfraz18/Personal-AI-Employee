#!/usr/bin/env python3
"""
WhatsApp Watcher - Continuously monitors WhatsApp Web for new messages.

This script runs as a continuous daemon that:
1. Polls WhatsApp Web at regular intervals using Playwright
2. Creates task files for new messages
3. Logs all actions to the vault
4. Integrates with the orchestrator

Usage:
    python watch_whatsapp.py --vault ./AI_Employee_Vault
    python watch_whatsapp.py --vault ./AI_Employee_Vault --live
    python watch_whatsapp.py --vault ./AI_Employee_Vault --wait-login  # First time setup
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

from skills.whatsapp_listener_skill import WhatsAppListenerSkill
from skills.task_logger_skill import TaskLoggerSkill


class WhatsAppWatcher:
    """
    Continuous WhatsApp watcher that creates task files for new messages.
    """

    def __init__(
        self,
        vault_path: str,
        interval: int = 60,
        session_path: Optional[str] = None,
        dry_run: bool = True,
    ):
        self.vault_path = Path(vault_path)
        self.interval = interval
        self.session_path = session_path or os.getenv("WHATSAPP_SESSION_PATH")
        self.dry_run = dry_run
        self.is_running = False

        # Initialize skill (using context manager pattern)
        self.whatsapp_skill = WhatsAppListenerSkill(
            vault_path=str(self.vault_path),
            session_path=self.session_path,
            headless=False,  # WhatsApp needs visible browser for QR scan
        )
        self.logger_skill = TaskLoggerSkill(vault_path=str(self.vault_path))

        # Setup logging
        self.logger = self._setup_logging()

        # State
        self.messages_processed = 0

    def _setup_logging(self) -> logging.Logger:
        """Setup logging to both console and file."""
        logger = logging.getLogger("WhatsAppWatcher")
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
                log_dir / f"watch_whatsapp_{datetime.now().strftime('%Y%m%d')}.log"
            )
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)

        return logger

    def check_login(self) -> bool:
        """Ensure WhatsApp is logged in."""
        try:
            return self.whatsapp_skill._check_login()
        except Exception as e:
            self.logger.error(f"Error checking login: {e}")
            return False

    def wait_for_login(self, timeout: int = 120) -> bool:
        """Wait for user to scan QR code."""
        self.logger.info("Waiting for QR code scan...")
        return self.whatsapp_skill.wait_for_login(timeout=timeout)

    def check_for_messages(self) -> List[Dict[str, Any]]:
        """Check for new WhatsApp messages."""
        try:
            # Check if logged in
            if not self.whatsapp_skill._is_logged_in:
                if not self.check_login():
                    self.logger.warning("Not logged in to WhatsApp Web")
                    return []

            messages = self.whatsapp_skill.check_new_messages()
            return [
                {
                    'id': m.id,
                    'from_name': m.from_name,
                    'from_number': m.from_number,
                    'body': m.body,
                    'timestamp': m.timestamp,
                    'is_group': m.is_group,
                    'group_name': m.group_name,
                }
                for m in messages
            ]
        except Exception as e:
            self.logger.error(f"Error checking messages: {e}")
            return []

    def create_task_file(self, message: Dict[str, Any]) -> Path:
        """Create a task file from a message."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sender = message.get('from_name', 'Unknown')
        safe_sender = "".join(c if c.isalnum() or c in '-_' else '_' for c in sender)[:40]

        filename = f"WHATSAPP_{timestamp}_{safe_sender}.md"
        needs_action = self.vault_path / "Needs_Action"
        needs_action.mkdir(parents=True, exist_ok=True)
        action_path = needs_action / filename

        # Determine skill based on content
        body = message.get('body', '').lower()

        skill = "Client_Communication_Skill"
        priority = "medium"

        if any(w in body for w in ['invoice', 'payment', 'money', 'transfer']):
            skill = "Data_Analysis_Skill"
        elif any(w in body for w in ['meet', 'schedule', 'call', 'zoom']):
            skill = "Task_Prioritization_Skill"

        if any(w in body for w in ['urgent', 'asap', 'emergency', 'now']):
            priority = "high"

        # Build content
        content_md = f"""---
Source: whatsapp
From: {message.get('from_name', 'Unknown')}
Subject: WhatsApp from {message.get('from_name', 'Unknown')}
Timestamp: {message.get('timestamp', datetime.now().isoformat())}
Detected_Skill: {skill}
Priority: {priority}
Type: message
Is_Group: {message.get('is_group', False)}
---

{message.get('body', '')}
"""

        action_path.write_text(content_md, encoding='utf-8')
        self.logger.info(f"Created task file: {filename}")

        return action_path

    def process_messages(self) -> int:
        """Process new messages and create task files."""
        messages = self.check_for_messages()
        processed = 0

        for msg in messages:
            try:
                task_file = self.create_task_file(msg)

                # Log event
                self.logger_skill.log_event(
                    event_type="whatsapp_message",
                    source="whatsapp",
                    details={
                        "from": msg.get('from_name'),
                        "preview": msg.get('body', '')[:100],
                        "task_file": str(task_file),
                    }
                )

                processed += 1
                self.messages_processed += 1

            except Exception as e:
                self.logger.error(f"Failed to process message: {e}")

        return processed

    def run(self) -> None:
        """Run the watcher loop."""
        self.is_running = True
        self.logger.info(f"Starting WhatsApp Watcher (interval: {self.interval}s, dry_run: {self.dry_run})")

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
                    processed = self.process_messages()
                    if processed > 0:
                        self.logger.info(f"Processed {processed} message(s)")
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
        self.whatsapp_skill.close()
        self.logger.info(f"WhatsApp Watcher stopped. Processed {self.messages_processed} message(s) total")


def main():
    from dotenv import load_dotenv
    load_dotenv()

    parser = argparse.ArgumentParser(description="WhatsApp Watcher")
    parser.add_argument("--vault", default=os.getenv("VAULT_PATH", "./AI_Employee_Vault"))
    parser.add_argument("--interval", type=int, default=60)
    parser.add_argument("--session", help="Session file path")
    parser.add_argument("--live", action="store_true", help="Live mode")
    parser.add_argument("--wait-login", action="store_true", help="Wait for QR scan first")
    parser.add_argument("--once", action="store_true", help="Run once and exit")
    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()
    if not vault_path.exists():
        print(f"Error: Vault path does not exist: {vault_path}")
        return 1

    watcher = WhatsAppWatcher(
        vault_path=str(vault_path),
        interval=args.interval,
        session_path=args.session,
        dry_run=not args.live,
    )

    print(f"WhatsApp Watcher")
    print(f"  Vault: {vault_path}")
    print(f"  Interval: {args.interval}s")
    print(f"  Mode: {'Dry Run' if not args.live else 'LIVE'}")
    print()

    # Handle first-time login
    if args.wait_login:
        print("Waiting for QR code scan...")
        print("Please open WhatsApp on your phone and scan the QR code.")
        if watcher.wait_for_login():
            print("Successfully logged in!")
        else:
            print("Failed to log in within timeout")
            return 1

    if args.once:
        processed = watcher.process_messages()
        print(f"Processed {processed} message(s)")
    else:
        watcher.run()

    return 0


if __name__ == "__main__":
    sys.exit(main())
