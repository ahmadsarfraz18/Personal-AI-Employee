#!/usr/bin/env python3
"""
Scheduler - Schedule and manage periodic tasks.

Provides:
- Scheduled action execution
- Recurring task management
- Cron-like scheduling
"""

import os
import time
import logging
import threading
from pathlib import Path
from datetime import datetime, timedelta
from typing import Callable, Dict, Any, List, Optional
from dataclasses import dataclass, field
from croniter import croniter

from audit_logger import AuditLogger


logger = logging.getLogger("Scheduler")


@dataclass
class ScheduledTask:
    """A scheduled task definition."""
    name: str
    action: str
    cron_expression: str
    parameters: Dict[str, Any] = field(default_factory=dict)
    enabled: bool = True
    last_run: Optional[datetime] = None
    next_run: Optional[datetime] = None
    run_count: int = 0


class Scheduler:
    """
    Task scheduler for recurring actions.

    Usage:
        scheduler = Scheduler(vault_path)
        scheduler.schedule("daily_report", "generate_report", "0 9 * * *")
        scheduler.start()
    """

    def __init__(self, vault_path: str = "./AI_Employee_Vault"):
        self.vault_path = Path(vault_path)
        self.running = False
        self.tasks: Dict[str, ScheduledTask] = {}
        self.audit_logger = AuditLogger(vault_path)

        # Setup logging
        log_dir = self.vault_path / "Logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"scheduler_{datetime.now().strftime('%Y%m%d')}.log"

        handler = logging.FileHandler(log_file)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        ))
        logger.addHandler(handler)

    def schedule(
        self,
        name: str,
        action: str,
        cron_expression: str,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Schedule a task.

        Args:
            name: Task name
            action: Action to execute
            cron_expression: Cron expression (minute hour day month weekday)
            parameters: Action parameters

        Returns:
            True if scheduled successfully
        """
        try:
            # Validate cron expression
            cron = croniter(cron_expression)
            next_run = cron.get_next(datetime)

            task = ScheduledTask(
                name=name,
                action=action,
                cron_expression=cron_expression,
                parameters=parameters or {},
                next_run=next_run,
            )

            self.tasks[name] = task
            logger.info(f"Scheduled task: {name} ({cron_expression}) -> next run: {next_run}")

            return True

        except Exception as e:
            logger.error(f"Failed to schedule task {name}: {e}")
            return False

    def unschedule(self, name: str) -> bool:
        """Remove a scheduled task."""
        if name in self.tasks:
            del self.tasks[name]
            logger.info(f"Unscheduled task: {name}")
            return True
        return False

    def start(self) -> None:
        """Start the scheduler."""
        logger.info("Scheduler starting...")
        self.running = True

        self.audit_logger.log_action(
            action="scheduler_start",
            actor="Scheduler",
            actor_type="system",
            result="success",
        )

        while self.running:
            try:
                self._check_and_run_tasks()
                time.sleep(60)  # Check every minute

            except Exception as e:
                logger.error(f"Scheduler error: {e}")
                time.sleep(60)

    def stop(self) -> None:
        """Stop the scheduler."""
        logger.info("Scheduler stopping...")
        self.running = False

        self.audit_logger.log_action(
            action="scheduler_stop",
            actor="Scheduler",
            actor_type="system",
            result="success",
        )

    def _check_and_run_tasks(self) -> None:
        """Check if any tasks need to run."""
        now = datetime.now()

        for name, task in self.tasks.items():
            if not task.enabled:
                continue

            if task.next_run and now >= task.next_run:
                self._run_task(task)

    def _run_task(self, task: ScheduledTask) -> None:
        """Execute a scheduled task."""
        logger.info(f"Running scheduled task: {task.name}")

        self.audit_logger.log_action(
            action=f"scheduled_{task.action}",
            actor="Scheduler",
            actor_type="system",
            parameters=task.parameters,
            result="in_progress",
        )

        try:
            # Execute the action
            from orchestrator.orchestrator import Orchestrator
            orch = Orchestrator(str(self.vault_path))
            orch._dispatch_action(task.action, task.parameters)

            task.run_count += 1
            task.last_run = datetime.now()

            # Calculate next run time
            cron = croniter(task.cron_expression, task.last_run)
            task.next_run = cron.get_next(datetime)

            self.audit_logger.log_action(
                action=f"scheduled_{task.action}",
                actor="Scheduler",
                actor_type="system",
                parameters=task.parameters,
                result="success",
            )

            logger.info(f"Task {task.name} completed. Next run: {task.next_run}")

        except Exception as e:
            logger.error(f"Task {task.name} failed: {e}")

            self.audit_logger.log_action(
                action=f"scheduled_{task.action}",
                actor="Scheduler",
                actor_type="system",
                parameters=task.parameters,
                result="failure",
                result_details=str(e),
            )

    def get_scheduled_tasks(self) -> List[Dict[str, Any]]:
        """Get list of scheduled tasks."""
        return [
            {
                "name": t.name,
                "action": t.action,
                "cron": t.cron_expression,
                "enabled": t.enabled,
                "last_run": t.last_run.isoformat() if t.last_run else None,
                "next_run": t.next_run.isoformat() if t.next_run else None,
                "run_count": t.run_count,
            }
            for t in self.tasks.values()
        ]


def main():
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="AI Employee Scheduler")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--list", action="store_true", help="List scheduled tasks")
    args = parser.parse_args()

    scheduler = Scheduler(args.vault)

    if args.list:
        tasks = scheduler.get_scheduled_tasks()
        for task in tasks:
            print(f"{task['name']}: {task['cron']} -> next: {task['next_run']}")
    else:
        scheduler.start()


if __name__ == "__main__":
    main()