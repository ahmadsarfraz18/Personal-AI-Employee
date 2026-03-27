#!/usr/bin/env python3
"""
LinkedIn Watcher - Continuously monitors LinkedIn for new notifications and messages.

This script runs as a continuous daemon that:
1. Polls LinkedIn at regular intervals using Playwright
2. Creates task files for new notifications
3. Logs all actions to the vault
4. Integrates with the orchestrator

Usage:
    python watch_linkedin.py --vault ./AI_Employee_Vault
    python watch_linkedin.py --vault ./AI_Employee_Vault --live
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

from skills.linkedin_notifier_skill import LinkedInNotifierSkill
from skills.task_logger_skill import TaskLoggerSkill


class LinkedInWatcher:
    """
    Continuous LinkedIn watcher that creates task files for new notifications.
    """

    def __init__(
        self,
        vault_path: str,
        interval: int = 300,
        session_path: Optional[str] = None,
        dry_run: bool = True,
    ):
        self.vault_path = Path(vault_path)
        self.interval = interval
        self.session_path = session_path or os.getenv("LINKEDIN_SESSION_PATH")
        self.dry_run = dry_run
        self.is_running = False

        # Initialize skills
        self.linkedin_skill = LinkedInNotifierSkill(
            vault_path=str(self.vault_path),
            session_path=self.session_path,
            headless=True,
        )
        self.logger_skill = TaskLoggerSkill(vault_path=str(self.vault_path))

        # Setup logging
        self.logger = self._setup_logging()

        # State
        self.notifications_processed = 0

    def _setup_logging(self) -> logging.Logger:
        """Setup logging to both console and file."""
        logger = logging.getLogger("LinkedInWatcher")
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
                log_dir / f"watch_linkedin_{datetime.now().strftime('%Y%m%d')}.log"
            )
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)

        return logger

    def check_for_notifications(self) -> List[Dict[str, Any]]:
        """Check for new LinkedIn notifications."""
        try:
            notifications = self.linkedin_skill.check_notifications()
            return [
                {
                    'id': n.id,
                    'type': n.type,
                    'actor': n.actor,
                    'content': n.content,
                    'timestamp': n.timestamp,
                    'link': n.link,
                }
                for n in notifications
            ]
        except Exception as e:
            self.logger.error(f"Error checking notifications: {e}")
            return []

    def check_for_messages(self) -> List[Dict[str, Any]]:
        """Check for new LinkedIn messages."""
        try:
            messages = self.linkedin_skill.check_messages()
            return messages
        except Exception as e:
            self.logger.error(f"Error checking messages: {e}")
            return []

    def create_task_file(self, notification: Dict[str, Any]) -> Path:
        """Create a task file from a notification."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        actor = notification.get('actor', 'Unknown')
        safe_actor = "".join(c if c.isalnum() or c in '-_' else '_' for c in actor)[:40]

        filename = f"LINKEDIN_{timestamp}_{safe_actor}.md"
        needs_action = self.vault_path / "Needs_Action"
        needs_action.mkdir(parents=True, exist_ok=True)
        action_path = needs_action / filename

        # Determine skill based on notification type
        notif_type = notification.get('type', 'activity')
        content = notification.get('content', '').lower()

        skill = "Social_Media_Response_Skill"
        priority = "medium"

        if notif_type == "connection":
            skill = "Client_Communication_Skill"
        elif any(w in content for w in ['job', 'opportunity', 'hiring', 'position']):
            skill = "Task_Prioritization_Skill"
        elif any(w in content for w in ['urgent', 'important']):
            priority = "high"

        # Build content
        content_md = f"""---
Source: linkedin
From: {notification.get('actor', 'Unknown')}
Subject: {notif_type.title()} from {notification.get('actor', 'Unknown')}
Timestamp: {notification.get('timestamp', datetime.now().isoformat())}
Detected_Skill: {skill}
Priority: {priority}
Type: {notif_type}
Link: {notification.get('link', '')}
---

{notification.get('content', '')}
"""

        action_path.write_text(content_md, encoding='utf-8')
        self.logger.info(f"Created task file: {filename}")

        return action_path

    def create_message_task_file(self, message: Dict[str, Any]) -> Path:
        """Create a task file from a message."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sender = message.get('from', 'Unknown')
        safe_sender = "".join(c if c.isalnum() or c in '-_' else '_' for c in sender)[:40]

        filename = f"LINKEDIN_MSG_{timestamp}_{safe_sender}.md"
        needs_action = self.vault_path / "Needs_Action"
        needs_action.mkdir(parents=True, exist_ok=True)
        action_path = needs_action / filename

        # Build content
        content_md = f"""---
Source: linkedin
From: {message.get('from', 'Unknown')}
Subject: LinkedIn Message
Timestamp: {datetime.now().isoformat()}
Detected_Skill: Client_Communication_Skill
Priority: medium
Type: message
---

{message.get('preview', '')}
"""

        action_path.write_text(content_md, encoding='utf-8')
        self.logger.info(f"Created message task file: {filename}")

        return action_path

    def process_notifications(self) -> int:
        """Process new notifications and create task files."""
        processed = 0

        # Check notifications
        notifications = self.check_for_notifications()
        for notif in notifications:
            try:
                task_file = self.create_task_file(notif)

                # Log event
                self.logger_skill.log_event(
                    event_type="linkedin_notification",
                    source="linkedin",
                    details={
                        "type": notif.get('type'),
                        "actor": notif.get('actor'),
                        "task_file": str(task_file),
                    }
                )

                processed += 1
                self.notifications_processed += 1

            except Exception as e:
                self.logger.error(f"Failed to process notification: {e}")

        # Check messages
        messages = self.check_for_messages()
        for msg in messages:
            try:
                task_file = self.create_message_task_file(msg)

                # Log event
                self.logger_skill.log_event(
                    event_type="linkedin_message",
                    source="linkedin",
                    details={
                        "from": msg.get('from'),
                        "preview": msg.get('preview', '')[:100],
                        "task_file": str(task_file),
                    }
                )

                processed += 1
                self.notifications_processed += 1

            except Exception as e:
                self.logger.error(f"Failed to process message: {e}")

        return processed

    def run(self) -> None:
        """Run the watcher loop."""
        self.is_running = True
        self.logger.info(f"Starting LinkedIn Watcher (interval: {self.interval}s, dry_run: {self.dry_run})")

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
                    processed = self.process_notifications()
                    if processed > 0:
                        self.logger.info(f"Processed {processed} notification(s)/message(s)")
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
        self.linkedin_skill.close()
        self.logger.info(f"LinkedIn Watcher stopped. Processed {self.notifications_processed} item(s) total")


def main():
    from dotenv import load_dotenv
    load_dotenv()

    parser = argparse.ArgumentParser(description="LinkedIn Watcher")
    parser.add_argument("--vault", default=os.getenv("VAULT_PATH", "./AI_Employee_Vault"))
    parser.add_argument("--interval", type=int, default=300)
    parser.add_argument("--session", help="Session file path")
    parser.add_argument("--live", action="store_true", help="Live mode")
    parser.add_argument("--once", action="store_true", help="Run once and exit")
    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()
    if not vault_path.exists():
        print(f"Error: Vault path does not exist: {vault_path}")
        return 1

    watcher = LinkedInWatcher(
        vault_path=str(vault_path),
        interval=args.interval,
        session_path=args.session,
        dry_run=not args.live,
    )

    print(f"LinkedIn Watcher")
    print(f"  Vault: {vault_path}")
    print(f"  Interval: {args.interval}s")
    print(f"  Mode: {'Dry Run' if not args.live else 'LIVE'}")
    print()

    if args.once:
        processed = watcher.process_notifications()
        print(f"Processed {processed} item(s)")
    else:
        watcher.run()

    return 0


if __name__ == "__main__":
    sys.exit(main())
