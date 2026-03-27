#!/usr/bin/env python3
"""
Task Logger Skill - Logs tasks and actions into the AI Employee Vault.

This skill provides the ability to:
- Log events and actions to structured JSON files
- Track task history and metrics
- Generate reports from logged data
- Maintain audit trail of all system activities

Usage:
    skill = TaskLoggerSkill()
    skill.log_event("email_received", {"from": "user@example.com", "subject": "Hello"})
    skill.log_action("task_completed", {"task_id": "123", "result": "success"})
"""

import os
import json
import logging
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict, field


@dataclass
class Event:
    """Represents a logged event."""
    timestamp: str
    event_type: str
    source: str
    details: Dict[str, Any]
    status: str = "pending"


@dataclass
class Action:
    """Represents a completed action."""
    timestamp: str
    action_type: str
    source: str
    target: str
    result: str
    details: Dict[str, Any] = field(default_factory=dict)
    duration_ms: Optional[int] = None


class TaskLoggerSkill:
    """
    Skill for logging tasks and actions to the vault.

    Maintains:
    - Event logs: Incoming events (emails, messages, etc.)
    - Action logs: Actions taken by the system
    - Task logs: Task processing history
    - Metrics: Aggregated statistics

    Logs are stored in:
    - vault/logs/events.json
    - vault/logs/actions.json
    - vault/logs/tasks.json
    """

    def __init__(
        self,
        vault_path: str = "./AI_Employee_Vault",
        retention_days: int = 30,
    ):
        """
        Initialize Task Logger Skill.

        Args:
            vault_path: Path to AI Employee Vault
            retention_days: Days to keep logs before cleanup
        """
        self.vault_path = Path(vault_path)
        self.retention_days = retention_days

        # Paths
        self.logs_path = self.vault_path / "logs"
        self.events_path = self.logs_path / "events.json"
        self.actions_path = self.logs_path / "actions.json"
        self.tasks_path = self.logs_path / "tasks.json"
        self.metrics_path = self.logs_path / "metrics.json"

        # Ensure logs directory exists
        self.logs_path.mkdir(parents=True, exist_ok=True)

        # Logging
        self.logger = logging.getLogger("TaskLoggerSkill")
        self._setup_logging()

        # In-memory cache
        self._events: List[Dict] = []
        self._actions: List[Dict] = []
        self._tasks: List[Dict] = []

        # Load existing logs
        self._load_logs()

    def _setup_logging(self) -> None:
        """Configure logging for the skill."""
        if not self.logger.handlers:
            self.logger.setLevel(logging.INFO)
            handler = logging.FileHandler(
                self.logs_path / f"task_logger_{datetime.now().strftime('%Y%m%d')}.log"
            )
            handler.setFormatter(logging.Formatter(
                "%(asctime)s - %(levelname)s - %(message)s"
            ))
            self.logger.addHandler(handler)

    def _load_logs(self) -> None:
        """Load existing logs from disk."""
        # Load events
        if self.events_path.exists():
            try:
                with open(self.events_path, 'r') as f:
                    self._events = json.load(f)
                self.logger.info(f"Loaded {len(self._events)} events")
            except Exception as e:
                self.logger.error(f"Failed to load events: {e}")

        # Load actions
        if self.actions_path.exists():
            try:
                with open(self.actions_path, 'r') as f:
                    self._actions = json.load(f)
                self.logger.info(f"Loaded {len(self._actions)} actions")
            except Exception as e:
                self.logger.error(f"Failed to load actions: {e}")

        # Load tasks
        if self.tasks_path.exists():
            try:
                with open(self.tasks_path, 'r') as f:
                    self._tasks = json.load(f)
                self.logger.info(f"Loaded {len(self._tasks)} tasks")
            except Exception as e:
                self.logger.error(f"Failed to load tasks: {e}")

    def _save_logs(self) -> None:
        """Save logs to disk."""
        try:
            with open(self.events_path, 'w') as f:
                json.dump(self._events, f, indent=2)

            with open(self.actions_path, 'w') as f:
                json.dump(self._actions, f, indent=2)

            with open(self.tasks_path, 'w') as f:
                json.dump(self._tasks, f, indent=2)

        except Exception as e:
            self.logger.error(f"Failed to save logs: {e}")

    def log_event(
        self,
        event_type: str,
        details: Dict[str, Any],
        source: str = "system",
    ) -> str:
        """
        Log an event.

        Args:
            event_type: Type of event (e.g., "email_received", "message_detected")
            details: Event details
            source: Source of event (e.g., "gmail", "whatsapp", "linkedin")

        Returns:
            Event ID
        """
        event_id = f"{event_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        event = {
            "id": event_id,
            "timestamp": datetime.now().isoformat(),
            "event_type": event_type,
            "source": source,
            "details": details,
            "status": "logged",
        }

        self._events.append(event)
        self._save_logs()

        self.logger.info(f"Logged event: {event_type} from {source}")
        return event_id

    def log_action(
        self,
        action_type: str,
        source: str,
        target: str,
        result: str,
        details: Optional[Dict[str, Any]] = None,
        duration_ms: Optional[int] = None,
    ) -> str:
        """
        Log an action taken by the system.

        Args:
            action_type: Type of action (e.g., "email_processed", "message_sent")
            source: Source of the task
            target: Target of the action
            result: Result status (success, failed, pending)
            details: Additional details
            duration_ms: Duration of the action in milliseconds

        Returns:
            Action ID
        """
        action_id = f"{action_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        action = {
            "id": action_id,
            "timestamp": datetime.now().isoformat(),
            "action_type": action_type,
            "source": source,
            "target": target,
            "result": result,
            "details": details or {},
            "duration_ms": duration_ms,
        }

        self._actions.append(action)
        self._save_logs()

        self.logger.info(f"Logged action: {action_type} -> {target} ({result})")
        return action_id

    def log_task(
        self,
        task_id: str,
        task_type: str,
        source: str,
        status: str,
        agent: Optional[str] = None,
        skill: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Log a task processing event.

        Args:
            task_id: Task identifier
            task_type: Type of task
            source: Source channel
            status: Task status (created, in_progress, completed, failed)
            agent: Agent that processed the task
            skill: Skill used
            details: Additional details
        """
        task = {
            "id": task_id,
            "timestamp": datetime.now().isoformat(),
            "task_type": task_type,
            "source": source,
            "status": status,
            "agent": agent,
            "skill": skill,
            "details": details or {},
        }

        self._tasks.append(task)
        self._save_logs()

        self.logger.info(f"Logged task: {task_id} ({status})")

    def get_events(
        self,
        event_type: Optional[str] = None,
        source: Optional[str] = None,
        since: Optional[datetime] = None,
        limit: int = 100,
    ) -> List[Dict]:
        """
        Get events with optional filters.

        Args:
            event_type: Filter by event type
            source: Filter by source
            since: Filter by timestamp (return events after this)
            limit: Maximum number of events to return

        Returns:
            List of events
        """
        events = self._events

        if event_type:
            events = [e for e in events if e.get("event_type") == event_type]

        if source:
            events = [e for e in events if e.get("source") == source]

        if since:
            since_iso = since.isoformat()
            events = [e for e in events if e.get("timestamp", "") >= since_iso]

        return events[-limit:]

    def get_actions(
        self,
        action_type: Optional[str] = None,
        source: Optional[str] = None,
        result: Optional[str] = None,
        since: Optional[datetime] = None,
        limit: int = 100,
    ) -> List[Dict]:
        """
        Get actions with optional filters.

        Args:
            action_type: Filter by action type
            source: Filter by source
            result: Filter by result (success, failed)
            since: Filter by timestamp
            limit: Maximum number of actions to return

        Returns:
            List of actions
        """
        actions = self._actions

        if action_type:
            actions = [a for a in actions if a.get("action_type") == action_type]

        if source:
            actions = [a for a in actions if a.get("source") == source]

        if result:
            actions = [a for a in actions if a.get("result") == result]

        if since:
            since_iso = since.isoformat()
            actions = [a for a in actions if a.get("timestamp", "") >= since_iso]

        return actions[-limit:]

    def get_metrics(self) -> Dict[str, Any]:
        """
        Get aggregated metrics.

        Returns:
            Dictionary with metrics
        """
        now = datetime.now()
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        this_week = now - timedelta(days=7)
        this_month = now - timedelta(days=30)

        # Count events by type
        event_counts = {}
        for event in self._events:
            etype = event.get("event_type", "unknown")
            event_counts[etype] = event_counts.get(etype, 0) + 1

        # Count events by source
        source_counts = {}
        for event in self._events:
            source = event.get("source", "unknown")
            source_counts[source] = source_counts.get(source, 0) + 1

        # Count actions by result
        result_counts = {"success": 0, "failed": 0, "pending": 0}
        for action in self._actions:
            result = action.get("result", "pending")
            if result in result_counts:
                result_counts[result] += 1

        # Today's stats
        today_events = len([e for e in self._events if e.get("timestamp", "") >= today.isoformat()])
        today_actions = len([a for a in self._actions if a.get("timestamp", "") >= today.isoformat()])

        # This week's stats
        week_events = len([e for e in self._events if e.get("timestamp", "") >= this_week.isoformat()])
        week_actions = len([a for a in self._actions if a.get("timestamp", "") >= this_week.isoformat()])

        return {
            "generated_at": now.isoformat(),
            "total_events": len(self._events),
            "total_actions": len(self._actions),
            "total_tasks": len(self._tasks),
            "event_counts": event_counts,
            "source_counts": source_counts,
            "result_counts": result_counts,
            "today": {
                "events": today_events,
                "actions": today_actions,
            },
            "this_week": {
                "events": week_events,
                "actions": week_actions,
            },
            "this_month": {
                "events": len([e for e in self._events if e.get("timestamp", "") >= this_month.isoformat()]),
                "actions": len([a for a in self._actions if a.get("timestamp", "") >= this_month.isoformat()]),
            },
        }

    def generate_report(
        self,
        period: str = "daily",
        format: str = "json",
    ) -> Dict[str, Any]:
        """
        Generate a report for the specified period.

        Args:
            period: Report period (daily, weekly, monthly)
            format: Output format (json, markdown)

        Returns:
            Report data
        """
        now = datetime.now()

        if period == "daily":
            since = now - timedelta(days=1)
        elif period == "weekly":
            since = now - timedelta(days=7)
        else:  # monthly
            since = now - timedelta(days=30)

        events = [e for e in self._events if e.get("timestamp", "") >= since.isoformat()]
        actions = [a for a in self._actions if a.get("timestamp", "") >= since.isoformat()]
        tasks = [t for t in self._tasks if t.get("timestamp", "") >= since.isoformat()]

        report = {
            "period": period,
            "from": since.isoformat(),
            "to": now.isoformat(),
            "summary": {
                "total_events": len(events),
                "total_actions": len(actions),
                "total_tasks": len(tasks),
            },
            "events_by_source": {},
            "actions_by_result": {},
            "top_tasks": [],
        }

        # Events by source
        for event in events:
            source = event.get("source", "unknown")
            report["events_by_source"][source] = report["events_by_source"].get(source, 0) + 1

        # Actions by result
        for action in actions:
            result = action.get("result", "unknown")
            report["actions_by_result"][result] = report["actions_by_result"].get(result, 0) + 1

        # Task status breakdown
        task_status = {}
        for task in tasks:
            status = task.get("status", "unknown")
            task_status[status] = task_status.get(status, 0) + 1

        report["task_status"] = task_status

        # Save report
        reports_path = self.vault_path / "reports"
        reports_path.mkdir(parents=True, exist_ok=True)

        report_file = reports_path / f"report_{period}_{now.strftime('%Y%m%d')}.json"
        with open(report_file, 'w') as f:
            json.dump(report, f, indent=2)

        self.logger.info(f"Generated {period} report: {report_file}")

        return report

    def cleanup_old_logs(self) -> int:
        """
        Remove logs older than retention period.

        Returns:
            Number of entries removed
        """
        cutoff = datetime.now() - timedelta(days=self.retention_days)
        cutoff_iso = cutoff.isoformat()

        initial_count = len(self._events) + len(self._actions) + len(self._tasks)

        self._events = [e for e in self._events if e.get("timestamp", "") >= cutoff_iso]
        self._actions = [a for a in self._actions if a.get("timestamp", "") >= cutoff_iso]
        self._tasks = [t for t in self._tasks if t.get("timestamp", "") >= cutoff_iso]

        final_count = len(self._events) + len(self._actions) + len(self._tasks)
        removed = initial_count - final_count

        if removed > 0:
            self._save_logs()
            self.logger.info(f"Cleaned up {removed} old log entries")

        return removed

    def clear_logs(self) -> None:
        """Clear all logs (use with caution)."""
        self._events = []
        self._actions = []
        self._tasks = []
        self._save_logs()
        self.logger.warning("All logs cleared")

    def get_stats(self) -> Dict:
        """Get skill statistics."""
        return {
            "skill": "TaskLoggerSkill",
            "events_count": len(self._events),
            "actions_count": len(self._actions),
            "tasks_count": len(self._tasks),
            "retention_days": self.retention_days,
        }


# CLI for standalone testing
def main():
    import argparse

    parser = argparse.ArgumentParser(description="Task Logger Skill")
    parser.add_argument("--vault", default="./AI_Employee_Vault", help="Vault path")
    parser.add_argument("--report", choices=["daily", "weekly", "monthly"], help="Generate report")
    parser.add_argument("--metrics", action="store_true", help="Show metrics")
    parser.add_argument("--cleanup", action="store_true", help="Clean up old logs")
    args = parser.parse_args()

    skill = TaskLoggerSkill(vault_path=args.vault)

    if args.report:
        report = skill.generate_report(period=args.report)
        print(json.dumps(report, indent=2))

    if args.metrics:
        metrics = skill.get_metrics()
        print(json.dumps(metrics, indent=2))

    if args.cleanup:
        removed = skill.cleanup_old_logs()
        print(f"Removed {removed} old log entries")

    return 0


if __name__ == "__main__":
    exit(main())
