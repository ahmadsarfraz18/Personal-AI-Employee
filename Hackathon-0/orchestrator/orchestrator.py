#!/usr/bin/env python3
"""
Orchestrator - Main coordination system for AI Employee.

Coordinates:
- Watchers (gmail, whatsapp, etc.)
- MCP services
- Action processing
- Error handling
- Audit logging
"""

import os
import sys
import time
import signal
import logging
import threading
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List

from error_handler import ActionQueue, ServiceHealthTracker, handle_failure, FailureType
from audit_logger import AuditLogger
from skill_loader import SkillLoader


logger = logging.getLogger("Orchestrator")


class Orchestrator:
    """
    Main orchestrator for the AI Employee system.

    Manages:
    - Watcher processes
    - Action queue processing
    - Skill execution
    - Error handling and graceful degradation
    """

    def __init__(self, vault_path: str = "./AI_Employee_Vault"):
        self.vault_path = Path(vault_path)
        self.running = False
        self.threads: List[threading.Thread] = []

        # Initialize components
        self.audit_logger = AuditLogger(vault_path)
        self.action_queue = ActionQueue(vault_path)
        self.skill_loader = SkillLoader(vault_path)

        # Service health tracking
        self.services = {
            "gmail": ServiceHealthTracker("gmail"),
            "whatsapp": ServiceHealthTracker("whatsapp"),
            "linkedin": ServiceHealthTracker("linkedin"),
            "odoo": ServiceHealthTracker("odoo"),
            "mcp": ServiceHealthTracker("mcp"),
        }

        # Configure logging
        self._setup_logging()

    def _setup_logging(self) -> None:
        """Configure orchestrator logging."""
        log_dir = self.vault_path / "Logs"
        log_dir.mkdir(parents=True, exist_ok=True)

        log_file = log_dir / f"orchestrator_{datetime.now().strftime('%Y%m%d')}.log"

        handler = logging.FileHandler(log_file)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        ))

        logger.addHandler(handler)
        logger.setLevel(logging.INFO)

    def start(self) -> None:
        """Start the orchestrator."""
        logger.info("=" * 60)
        logger.info("AI Employee Orchestrator Starting")
        logger.info("=" * 60)

        self.audit_logger.log_action(
            action="orchestrator_start",
            actor="Orchestrator",
            actor_type="system",
            result="success",
        )

        self.running = True

        # Start action queue processor
        processor = threading.Thread(target=self._process_queue, daemon=True)
        processor.start()
        self.threads.append(processor)

        logger.info("Orchestrator started successfully")

        # Keep running
        try:
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Orchestrator shutdown requested")
            self.stop()

    def stop(self) -> None:
        """Stop the orchestrator."""
        logger.info("Stopping orchestrator...")

        self.running = False

        self.audit_logger.log_action(
            action="orchestrator_stop",
            actor="Orchestrator",
            actor_type="system",
            result="success",
        )

        self.audit_logger.flush()

        logger.info("Orchestrator stopped")

    def _process_queue(self) -> None:
        """Process actions from the queue."""
        logger.info("Action queue processor started")

        while self.running:
            try:
                action = self.action_queue.dequeue()

                if action:
                    self._execute_action(action)
                else:
                    time.sleep(5)  # Wait for new actions

            except Exception as e:
                logger.error(f"Queue processing error: {e}")
                time.sleep(5)

    def _execute_action(self, action: Dict[str, Any]) -> None:
        """Execute a queued action."""
        action_id = action.get("id")
        action_type = action.get("type")
        parameters = action.get("parameters", {})

        logger.info(f"Executing action: {action_id} ({action_type})")

        self.audit_logger.log_action(
            action=action_type,
            actor="Orchestrator",
            actor_type="system",
            parameters=parameters,
            result="in_progress",
            task_id=action_id,
        )

        try:
            # Execute based on action type
            success = self._dispatch_action(action_type, parameters)

            if success:
                self.action_queue.mark_completed(action_id)
                self.audit_logger.log_action(
                    action=action_type,
                    actor="Orchestrator",
                    actor_type="system",
                    parameters=parameters,
                    result="success",
                    task_id=action_id,
                )
            else:
                self.action_queue.mark_failed(
                    action_id,
                    FailureType.API,
                    "Execution failed"
                )
                self.audit_logger.log_action(
                    action=action_type,
                    actor="Orchestrator",
                    actor_type="system",
                    parameters=parameters,
                    result="failure",
                    task_id=action_id,
                )

        except Exception as e:
            logger.error(f"Action execution error: {e}")

            failure_type = handle_failure(
                FailureType.UNKNOWN,
                {"action_type": action_type, "parameters": parameters}
            )

            self.action_queue.mark_failed(
                action_id,
                FailureType.UNKNOWN,
                str(e)
            )

            self.audit_logger.log_error(
                action_type,
                "Orchestrator",
                e,
                {"action_id": action_id}
            )

    def _dispatch_action(self, action_type: str, parameters: Dict[str, Any]) -> bool:
        """Dispatch action to appropriate skill."""
        if action_type == "send_email":
            from skills.email_skill import EmailSkill
            skill = EmailSkill(str(self.vault_path))
            result = skill.send_email(
                to=parameters.get("to"),
                subject=parameters.get("subject"),
                body=parameters.get("body"),
            )
            return result.get("success", False)

        elif action_type == "send_whatsapp":
            from skills.whatsapp_skill import WhatsAppSkill
            skill = WhatsAppSkill(str(self.vault_path))
            result = skill.send_message(
                to=parameters.get("to"),
                message=parameters.get("message"),
            )
            return result.get("success", False)

        elif action_type == "linkedin_post":
            from skills.social_media_skill import SocialMediaSkill
            skill = SocialMediaSkill(str(self.vault_path))
            result = skill.linkedin_post(content=parameters.get("content"))
            return result.get("success", False)

        elif action_type == "twitter_post":
            from skills.social_media_skill import SocialMediaSkill
            skill = SocialMediaSkill(str(self.vault_path))
            result = skill.twitter_post(text=parameters.get("text"))
            return result.get("success", False)

        logger.warning(f"Unknown action type: {action_type}")
        return False

    def get_status(self) -> Dict[str, Any]:
        """Get orchestrator status."""
        return {
            "running": self.running,
            "pending_actions": self.action_queue.get_pending_count(),
            "services": {
                name: tracker.get_status()
                for name, tracker in self.services.items()
            },
            "threads": len(self.threads),
        }


def main():
    """CLI entry point."""
    import argparse
    from dotenv import load_dotenv

    load_dotenv()

    parser = argparse.ArgumentParser(description="AI Employee Orchestrator")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()
    if not vault_path.exists():
        print(f"Error: Vault path does not exist: {vault_path}")
        return 1

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    orchestrator = Orchestrator(str(vault_path))

    # Handle signals
    def signal_handler(signum, frame):
        print("\nShutting down...")
        orchestrator.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    orchestrator.start()

    return 0


if __name__ == "__main__":
    sys.exit(main())