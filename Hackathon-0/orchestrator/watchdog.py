#!/usr/bin/env python3
"""
Watchdog - Monitor system health and recover from failures.

Provides:
- Service health monitoring
- Automatic recovery
- Alert generation
- Failure detection
"""

import os
import time
import logging
import threading
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from error_handler import ServiceHealthTracker, ActionQueue, FailureType
from audit_logger import AuditLogger


logger = logging.getLogger("Watchdog")


class Watchdog:
    """
    System health watchdog.

    Monitors:
    - External service availability
    - Action queue backlog
    - Watcher processes
    - Error rates

    Actions:
    - Restart failed services
    - Alert on critical failures
    - Queue recovery actions
    """

    def __init__(self, vault_path: str = "./AI_Employee_Vault"):
        self.vault_path = Path(vault_path)
        self.running = False

        # Service trackers
        self.services: Dict[str, ServiceHealthTracker] = {}

        # Configuration
        self.check_interval = int(os.getenv("WATCHDOG_INTERVAL", "60"))
        self.max_failures = int(os.getenv("WATCHDOG_MAX_FAILURES", "5"))
        self.alert_threshold = int(os.getenv("WATCHDOG_ALERT_THRESHOLD", "3"))

        # Initialize components
        self.audit_logger = AuditLogger(vault_path)
        self.action_queue = ActionQueue(vault_path)

        # Setup logging
        self._setup_logging()

    def _setup_logging(self) -> None:
        """Configure watchdog logging."""
        log_dir = self.vault_path / "Logs"
        log_dir.mkdir(parents=True, exist_ok=True)

        log_file = log_dir / f"watchdog_{datetime.now().strftime('%Y%m%d')}.log"

        handler = logging.FileHandler(log_file)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        ))

        logger.addHandler(handler)
        logger.setLevel(logging.INFO)

    def register_service(
        self,
        name: str,
        health_check: Optional[callable] = None,
    ) -> None:
        """Register a service for monitoring."""
        tracker = ServiceHealthTracker(name)
        tracker.health_check = health_check
        self.services[name] = tracker
        logger.info(f"Registered service for monitoring: {name}")

    def record_service_success(self, service_name: str) -> None:
        """Record a successful service operation."""
        if service_name in self.services:
            self.services[service_name].record_success()

    def record_service_failure(
        self,
        service_name: str,
        exception: Optional[Exception] = None,
    ) -> None:
        """Record a service failure."""
        if service_name in self.services:
            self.services[service_name].record_failure(exception)

            # Check if service needs recovery
            if not self.services[service_name].is_healthy():
                self._handle_service_failure(service_name)

    def _handle_service_failure(self, service_name: str) -> None:
        """Handle a service that has failed."""
        tracker = self.services[service_name]
        logger.warning(
            f"Service {service_name} is unhealthy: "
            f"{tracker.consecutive_failures} consecutive failures"
        )

        # Log the failure
        self.audit_logger.log_action(
            action="service_failure",
            actor="Watchdog",
            actor_type="system",
            parameters={
                "service": service_name,
                "consecutive_failures": tracker.consecutive_failures,
                "total_failures": tracker.failure_count,
            },
            result="failure",
        )

        # Check if we should alert
        if tracker.consecutive_failures >= self.alert_threshold:
            self._send_alert(service_name, tracker)

    def _send_alert(self, service_name: str, tracker: ServiceHealthTracker) -> None:
        """Send an alert about service health."""
        alert_message = (
            f"ALERT: Service {service_name} has {tracker.consecutive_failures} "
            f"consecutive failures (total: {tracker.failure_count}). "
            f"Last success: {tracker.last_success}, "
            f"Last failure: {tracker.last_failure}"
        )

        logger.critical(alert_message)

        # Create an alert file
        alerts_dir = self.vault_path / "Needs_Action"
        alerts_dir.mkdir(parents=True, exist_ok=True)

        alert_file = alerts_dir / f"ALERT_{service_name}_{datetime.now().strftime('%Y%m%d%H%M%S')}.md"
        alert_file.write_text(f"""---
Source: watchdog
Type: alert
Service: {service_name}
Timestamp: {datetime.now().isoformat()}
---

{alert_message}

## Service Status
- Consecutive Failures: {tracker.consecutive_failures}
- Total Failures: {tracker.failure_count}
- Last Success: {tracker.last_success}
- Last Failure: {tracker.last_failure}

## Recommended Actions
1. Check service logs for errors
2. Verify external service availability
3. Consider restarting the service
4. If persistent, escalate to human operator
""")

    def start(self) -> None:
        """Start the watchdog."""
        logger.info("=" * 60)
        logger.info("Watchdog Starting")
        logger.info("=" * 60)

        self.running = True

        self.audit_logger.log_action(
            action="watchdog_start",
            actor="Watchdog",
            actor_type="system",
            result="success",
        )

        # Main monitoring loop
        while self.running:
            try:
                self._check_system_health()
                time.sleep(self.check_interval)

            except Exception as e:
                logger.error(f"Watchdog error: {e}")
                time.sleep(self.check_interval)

    def stop(self) -> None:
        """Stop the watchdog."""
        logger.info("Watchdog stopping...")
        self.running = False

        self.audit_logger.log_action(
            action="watchdog_stop",
            actor="Watchdog",
            actor_type="system",
            result="success",
        )

    def _check_system_health(self) -> None:
        """Perform system health checks."""
        # Check action queue backlog
        pending = self.action_queue.get_pending_count()
        if pending > 100:
            logger.warning(f"Action queue backlog: {pending} pending actions")

            # Log warning
            self.audit_logger.log_action(
                action="queue_backlog_warning",
                actor="Watchdog",
                actor_type="system",
                parameters={"pending_count": pending},
                result="partial",
            )

        # Check for old pending actions
        self._check_stale_actions()

        # Log status
        if logger.isEnabledFor(logging.DEBUG):
            for name, tracker in self.services.items():
                logger.debug(f"Service {name}: {tracker.get_status()}")

    def _check_stale_actions(self) -> None:
        """Check for stale pending actions."""
        stale_threshold = datetime.now() - timedelta(hours=24)

        pending = self.action_queue.get_all_pending()

        for action in pending:
            created_at = action.get("created_at")
            if created_at:
                try:
                    created = datetime.fromisoformat(created_at)
                    if created < stale_threshold:
                        logger.warning(
                            f"Stale action found: {action['id']} "
                            f"(created: {created_at})"
                        )
                except Exception:
                    pass

    def get_status(self) -> Dict[str, Any]:
        """Get watchdog status."""
        return {
            "running": self.running,
            "services": {
                name: tracker.get_status()
                for name, tracker in self.services.items()
            },
            "pending_actions": self.action_queue.get_pending_count(),
            "check_interval": self.check_interval,
        }

    def get_service_health(self) -> Dict[str, bool]:
        """Get health status of all monitored services."""
        return {
            name: tracker.is_healthy()
            for name, tracker in self.services.items()
        }


def main():
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="AI Employee Watchdog")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--status", action="store_true", help="Show status")
    args = parser.parse_args()

    watchdog = Watchdog(args.vault)

    if args.status:
        status = watchdog.get_status()
        import json
        print(json.dumps(status, indent=2, default=str))
    else:
        watchdog.start()


if __name__ == "__main__":
    main()