#!/usr/bin/env python3
"""
Audit Logging System for AI Employee - Gold Tier.

Creates JSON log files in /Logs/YYYY-MM-DD.json and logs:
- Every action
- Actor (AI agent, watcher, human)
- Parameters
- Result
- Approval status

Usage:
    from audit_logger import AuditLogger, AuditEntry

    logger = AuditLogger(vault_path="./AI_Employee_Vault")
    logger.log_action(
        action="send_email",
        actor="Email_Agent",
        parameters={"to": "user@example.com", "body": "Hello"},
        result="success",
        approval_status="auto_approved"
    )
"""

import os
import json
import logging
from pathlib import Path
from datetime import datetime, date
from typing import Dict, Any, Optional, List
from enum import Enum
from dataclasses import dataclass, field, asdict
from threading import Lock

logger = logging.getLogger("AuditLogger")


class ActorType(Enum):
    """Types of actors that can perform actions."""
    AI_AGENT = "ai_agent"
    WATCHER = "watcher"
    HUMAN = "human"
    SYSTEM = "system"
    ORCHESTRATOR = "orchestrator"


class ApprovalStatus(Enum):
    """Approval status for actions."""
    AUTO_APPROVED = "auto_approved"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    NOT_REQUIRED = "not_required"


class ActionResult(Enum):
    """Result of an action."""
    SUCCESS = "success"
    FAILURE = "failure"
    PARTIAL = "partial"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


@dataclass
class AuditEntry:
    """Single audit log entry."""
    timestamp: str
    action: str
    actor: str
    actor_type: str
    parameters: Dict[str, Any]
    result: str
    result_details: Optional[str] = None
    approval_status: str = "not_required"
    approval_requested_by: Optional[str] = None
    duration_ms: Optional[int] = None
    source: Optional[str] = None
    task_id: Optional[str] = None
    error_type: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)


class AuditLogger:
    """
    Audit logging system that writes to daily JSON files.

    Log format: /Logs/YYYY-MM-DD.json

    Usage:
        logger = AuditLogger(vault_path="./AI_Employee_Vault")
        logger.log_action(...)
    """

    def __init__(self, vault_path: str = "./AI_Employee_Vault"):
        self.vault_path = Path(vault_path)
        self.log_dir = self.vault_path / "Logs"
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        self._current_entries: List[Dict[str, Any]] = []
        self._date: Optional[date] = None
        self._load_today()

    def _get_log_file(self, log_date: Optional[date] = None) -> Path:
        """Get the log file path for a specific date."""
        if log_date is None:
            log_date = date.today()
        return self.log_dir / f"{log_date.isoformat()}.json"

    def _load_today(self) -> None:
        """Load today's existing log entries."""
        self._date = date.today()
        log_file = self._get_log_file()

        if log_file.exists():
            try:
                with open(log_file, 'r') as f:
                    self._current_entries = json.load(f)
                logger.info(f"Loaded {len(self._current_entries)} entries from today's log")
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse log file: {e}")
                self._current_entries = []
        else:
            self._current_entries = []

    def _ensure_fresh(self) -> None:
        """Ensure we're working with today's log."""
        today = date.today()
        if self._date != today:
            self._save()
            self._load_today()

    def _save(self) -> None:
        """Save entries to today's log file."""
        if not self._current_entries:
            return

        log_file = self._get_log_file()
        try:
            with open(log_file, 'w') as f:
                json.dump(self._current_entries, f, indent=2, default=str)
            logger.debug(f"Saved {len(self._current_entries)} entries to log")
        except Exception as e:
            logger.error(f"Failed to save log: {e}")

    def log_action(
        self,
        action: str,
        actor: str,
        actor_type: str = "ai_agent",
        parameters: Optional[Dict[str, Any]] = None,
        result: str = "success",
        result_details: Optional[str] = None,
        approval_status: str = "not_required",
        approval_requested_by: Optional[str] = None,
        duration_ms: Optional[int] = None,
        source: Optional[str] = None,
        task_id: Optional[str] = None,
        error_type: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Log an action to the audit log.

        Args:
            action: Action name (e.g., "send_email", "post_whatsapp")
            actor: Actor identifier (e.g., "Email_Agent", "gmail_watcher")
            actor_type: Type of actor (ai_agent, watcher, human, system)
            parameters: Action parameters (will be sanitized of sensitive data)
            result: Result status (success, failure, partial)
            result_details: Additional result details
            approval_status: Approval status (auto_approved, pending_approval, etc.)
            approval_requested_by: Who requested approval
            duration_ms: Action duration in milliseconds
            source: Source of the action (gmail, whatsapp, linkedin, etc.)
            task_id: Related task ID
            error_type: Type of error if result is failure
            metadata: Additional metadata

        Returns:
            Entry ID
        """
        self._ensure_fresh()

        # Sanitize parameters (remove sensitive data)
        safe_params = self._sanitize_parameters(parameters or {})

        entry = AuditEntry(
            timestamp=datetime.now().isoformat(),
            action=action,
            actor=actor,
            actor_type=actor_type,
            parameters=safe_params,
            result=result,
            result_details=result_details,
            approval_status=approval_status,
            approval_requested_by=approval_requested_by,
            duration_ms=duration_ms,
            source=source,
            task_id=task_id,
            error_type=error_type,
            metadata=metadata or {},
        )

        entry_id = f"{action}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"

        with self._lock:
            self._current_entries.append(entry.to_dict())
            # Auto-save every 10 entries
            if len(self._current_entries) % 10 == 0:
                self._save()

        logger.info(f"Audit: {action} by {actor} - {result}")
        return entry_id

    def _sanitize_parameters(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Remove sensitive data from parameters."""
        sensitive_keys = {
            "password", "api_key", "secret", "token", "credential",
            "authorization", "access_token", "refresh_token", "private_key"
        }

        sanitized = {}
        for key, value in params.items():
            if key.lower() in sensitive_keys:
                sanitized[key] = "[REDACTED]"
            elif isinstance(value, dict):
                sanitized[key] = self._sanitize_parameters(value)
            elif isinstance(value, str) and len(value) > 500:
                sanitized[key] = value[:500] + "...[truncated]"
            else:
                sanitized[key] = value

        return sanitized

    def log_action_start(
        self,
        action: str,
        actor: str,
        actor_type: str = "ai_agent",
        parameters: Optional[Dict[str, Any]] = None,
        source: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> str:
        """
        Log the start of an action (for tracking duration).

        Returns:
            Entry ID that can be used to update with log_action_complete
        """
        self._ensure_fresh()

        safe_params = self._sanitize_parameters(parameters or {})

        entry = AuditEntry(
            timestamp=datetime.now().isoformat(),
            action=action,
            actor=actor,
            actor_type=actor_type,
            parameters=safe_params,
            result="in_progress",
            source=source,
            task_id=task_id,
        )

        entry_id = f"{action}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"

        with self._lock:
            self._current_entries.append(entry.to_dict())

        return entry_id

    def log_action_complete(
        self,
        entry_id: str,
        result: str = "success",
        result_details: Optional[str] = None,
        approval_status: str = "not_required",
        error_type: Optional[str] = None,
    ) -> None:
        """Update an existing entry with completion status."""
        self._ensure_fresh()

        with self._lock:
            for entry in self._current_entries:
                # Try to find by matching action and timestamp pattern
                if entry.get("action", "").startswith(entry_id.rsplit("_", 1)[0]):
                    # Calculate duration if possible
                    start_time = datetime.fromisoformat(entry["timestamp"])
                    duration = int((datetime.now() - start_time).total_seconds() * 1000)

                    entry["result"] = result
                    entry["result_details"] = result_details
                    entry["approval_status"] = approval_status
                    entry["duration_ms"] = duration
                    entry["completed_at"] = datetime.now().isoformat()

                    if error_type:
                        entry["error_type"] = error_type

                    break

        self._save()

    def log_approval(
        self,
        task_id: str,
        approver: str,
        approved: bool,
        comments: Optional[str] = None,
    ) -> None:
        """Log an approval decision."""
        self.log_action(
            action="human_approval",
            actor=approver,
            actor_type="human",
            parameters={"task_id": task_id, "comments": comments},
            result="success" if approved else "rejected",
            result_details=comments,
            approval_status="approved" if approved else "rejected",
            task_id=task_id,
        )

    def log_watcher_event(
        self,
        watcher_name: str,
        event_type: str,
        source_item_id: str,
        item_count: int = 1,
    ) -> None:
        """Log a watcher event."""
        self.log_action(
            action=event_type,
            actor=watcher_name,
            actor_type="watcher",
            parameters={"source_item_id": source_item_id, "item_count": item_count},
            result="success",
            source=watcher_name.lower().replace("_watcher", ""),
        )

    def log_error(
        self,
        action: str,
        actor: str,
        error: Exception,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Log an error occurrence."""
        self.log_action(
            action=action,
            actor=actor,
            parameters=context or {},
            result="failure",
            result_details=str(error),
            error_type=type(error).__name__,
        )

    def get_entries_for_date(self, log_date: Optional[date] = None) -> List[Dict[str, Any]]:
        """Get all entries for a specific date."""
        log_file = self._get_log_file(log_date)

        if not log_file.exists():
            return []

        try:
            with open(log_file, 'r') as f:
                return json.load(f)
        except json.JSONDecodeError:
            return []

    def get_entries_for_task(self, task_id: str) -> List[Dict[str, Any]]:
        """Get all entries related to a specific task."""
        self._ensure_fresh()

        with self._lock:
            return [
                entry for entry in self._current_entries
                if entry.get("task_id") == task_id
            ]

    def get_entries_by_actor(self, actor: str) -> List[Dict[str, Any]]:
        """Get all entries for a specific actor."""
        self._ensure_fresh()

        with self._lock:
            return [
                entry for entry in self._current_entries
                if entry.get("actor") == actor
            ]

    def get_failed_actions(self, since: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """Get all failed actions since a given time."""
        self._ensure_fresh()

        with self._lock:
            entries = [
                entry for entry in self._current_entries
                if entry.get("result") == "failure"
            ]

            if since:
                entries = [
                    e for e in entries
                    if datetime.fromisoformat(e["timestamp"]) >= since
                ]

            return entries

    def get_summary(self, log_date: Optional[date] = None) -> Dict[str, Any]:
        """Get a summary of entries for a date."""
        entries = self.get_entries_for_date(log_date)

        if not entries:
            return {
                "date": (log_date or date.today()).isoformat(),
                "total_actions": 0,
                "by_actor": {},
                "by_result": {},
                "by_approval": {},
            }

        by_actor: Dict[str, int] = {}
        by_result: Dict[str, int] = {}
        by_approval: Dict[str, int] = {}

        for entry in entries:
            actor = entry.get("actor", "unknown")
            result = entry.get("result", "unknown")
            approval = entry.get("approval_status", "unknown")

            by_actor[actor] = by_actor.get(actor, 0) + 1
            by_result[result] = by_result.get(result, 0) + 1
            by_approval[approval] = by_approval.get(approval, 0) + 1

        return {
            "date": (log_date or date.today()).isoformat(),
            "total_actions": len(entries),
            "by_actor": by_actor,
            "by_result": by_result,
            "by_approval": by_approval,
        }

    def flush(self) -> None:
        """Force save all pending entries."""
        self._ensure_fresh()
        with self._lock:
            self._save()

    def close(self) -> None:
        """Flush and close the logger."""
        self.flush()


# ------------------------------------------------------------------
# Decorator for automatic audit logging
# ------------------------------------------------------------------

def audit_log(
    action_name: Optional[str] = None,
    include_parameters: bool = True,
    actor_type: str = "ai_agent",
):
    """
    Decorator for automatic audit logging of functions.

    Usage:
        @audit_log(action_name="process_email", actor_type="ai_agent")
        def process_email(email_id, params):
            ...
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            import time
            from functools import wraps

            action = action_name or func.__name__
            start_time = time.time()

            # Extract parameters (skip self/cls)
            sig_params = {}
            if include_parameters:
                import inspect
                try:
                    sig = inspect.signature(func)
                    param_names = list(sig.parameters.keys())
                    for i, name in enumerate(param_names[1:], start=1):  # Skip self
                        if i < len(args):
                            sig_params[name] = str(args[i])
                        elif name in kwargs:
                            sig_params[name] = str(kwargs[name])
                except Exception:
                    pass

            logger_instance = AuditLogger()

            try:
                result = func(*args, **kwargs)
                duration = int((time.time() - start_time) * 1000)

                logger_instance.log_action(
                    action=action,
                    actor=func.__module__,
                    actor_type=actor_type,
                    parameters=sig_params if sig_params else None,
                    result="success",
                    duration_ms=duration,
                )

                return result

            except Exception as e:
                duration = int((time.time() - start_time) * 1000)

                logger_instance.log_action(
                    action=action,
                    actor=func.__module__,
                    actor_type=actor_type,
                    parameters=sig_params if sig_params else None,
                    result="failure",
                    result_details=str(e),
                    duration_ms=duration,
                    error_type=type(e).__name__,
                )

                raise

        return wrapper
    return decorator


# ------------------------------------------------------------------
# CLI for testing
# ------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(description="Audit Logger System Test")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--test-log", action="store_true", help="Test logging")
    parser.add_argument("--test-summary", action="store_true", help="Test summary")
    args = parser.parse_args()

    print("Audit Logging System Test")
    print("=" * 50)

    logger = AuditLogger(args.vault)

    if args.test_log:
        print("\n1. Testing action logging:")

        # Log various actions
        logger.log_action(
            action="send_email",
            actor="Email_Agent",
            actor_type="ai_agent",
            parameters={"to": "user@example.com", "subject": "Test"},
            result="success",
            approval_status="auto_approved",
            source="gmail",
        )

        logger.log_action(
            action="post_whatsapp",
            actor="WhatsApp_Agent",
            actor_type="ai_agent",
            parameters={"to": "+1234567890", "message": "Hello"},
            result="success",
            approval_status="pending_approval",
            source="whatsapp",
        )

        logger.log_approval(
            task_id="TASK_001",
            approver="manager@example.com",
            approved=True,
            comments="Approved",
        )

        print("   Logged 3 actions")

    if args.test_summary:
        print("\n2. Testing summary:")
        summary = logger.get_summary()
        print(f"   {json.dumps(summary, indent=2)}")

    logger.close()
    print("\nDone!")


if __name__ == "__main__":
    main()