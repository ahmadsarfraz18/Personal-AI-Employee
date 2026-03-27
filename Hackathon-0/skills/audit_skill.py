#!/usr/bin/env python3
"""
Audit Skill Implementation.

Provides centralized audit logging and reporting.
"""

import os
import json
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime, date, timedelta

from audit_logger import AuditLogger, ActorType, ApprovalStatus, ActionResult


class AuditSkill:
    """Skill for audit logging and reporting."""

    def __init__(self, vault_path: str = "./AI_Employee_Vault"):
        self.vault_path = Path(vault_path)
        self.log_dir = self.vault_path / "Logs"
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.logger = AuditLogger(vault_path)

    def log_action(
        self,
        action: str,
        actor: str,
        actor_type: str = "ai_agent",
        parameters: Optional[Dict[str, Any]] = None,
        result: str = "success",
        result_details: Optional[str] = None,
        approval_status: str = "not_required",
        source: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> str:
        """
        Log an action to the audit log.

        Args:
            action: Action name
            actor: Actor identifier
            actor_type: Type of actor (ai_agent, watcher, human, system)
            parameters: Action parameters
            result: Result status (success, failure, partial)
            result_details: Additional details
            approval_status: Approval status
            source: Source of action
            task_id: Related task ID

        Returns:
            Entry ID
        """
        return self.logger.log_action(
            action=action,
            actor=actor,
            actor_type=actor_type,
            parameters=parameters,
            result=result,
            result_details=result_details,
            approval_status=approval_status,
            source=source,
            task_id=task_id,
        )

    def log_action_start(
        self,
        action: str,
        actor: str,
        parameters: Optional[Dict[str, Any]] = None,
        source: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> str:
        """Log the start of an action."""
        return self.logger.log_action_start(
            action=action,
            actor=actor,
            parameters=parameters,
            source=source,
            task_id=task_id,
        )

    def log_action_complete(
        self,
        entry_id: str,
        result: str = "success",
        result_details: Optional[str] = None,
        approval_status: str = "not_required",
    ) -> None:
        """Update an action with completion status."""
        self.logger.log_action_complete(
            entry_id=entry_id,
            result=result,
            result_details=result_details,
            approval_status=approval_status,
        )

    def log_approval(
        self,
        task_id: str,
        approver: str,
        approved: bool,
        comments: Optional[str] = None,
    ) -> None:
        """Log an approval decision."""
        self.logger.log_approval(task_id, approver, approved, comments)

    def log_error(
        self,
        action: str,
        actor: str,
        error: Exception,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Log an error."""
        self.logger.log_error(action, actor, error, context)

    def get_logs(
        self,
        log_date: Optional[date] = None,
        action: Optional[str] = None,
        actor: Optional[str] = None,
        result: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get audit logs with optional filters.

        Args:
            log_date: Date to get logs for (defaults to today)
            action: Filter by action type
            actor: Filter by actor
            result: Filter by result

        Returns:
            List of audit entries
        """
        entries = self.logger.get_entries_for_date(log_date)

        if action:
            entries = [e for e in entries if e.get("action") == action]
        if actor:
            entries = [e for e in entries if e.get("actor") == actor]
        if result:
            entries = [e for e in entries if e.get("result") == result]

        return entries

    def get_logs_by_date_range(
        self,
        start_date: date,
        end_date: date,
    ) -> List[Dict[str, Any]]:
        """Get logs for a date range."""
        all_entries = []
        current = start_date

        while current <= end_date:
            entries = self.logger.get_entries_for_date(current)
            all_entries.extend(entries)
            current += timedelta(days=1)

        return all_entries

    def get_failed_actions(
        self,
        since: Optional[datetime] = None,
        include_partial: bool = True,
    ) -> List[Dict[str, Any]]:
        """Get all failed (or partial) actions."""
        entries = self.logger.get_failed_actions(since)

        if include_partial:
            return entries

        return [e for e in entries if e.get("result") == "failure"]

    def get_pending_approvals(
        self,
        log_date: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        """Get actions pending approval."""
        entries = self.logger.get_entries_for_date(log_date)
        return [
            e for e in entries
            if e.get("approval_status") in ["pending_approval", "pending"]
        ]

    def get_summary(
        self,
        log_date: Optional[date] = None,
    ) -> Dict[str, Any]:
        """Get summary statistics for a date."""
        return self.logger.get_summary(log_date)

    def generate_report(
        self,
        start_date: date,
        end_date: date,
        actor: Optional[str] = None,
        include_details: bool = False,
        format: str = "json",
    ) -> Dict[str, Any]:
        """
        Generate an audit report for a date range.

        Args:
            start_date: Report start date
            end_date: Report end date
            actor: Filter by actor (None for all)
            include_details: Include individual entries
            format: Output format (json, csv)

        Returns:
            Report dict
        """
        entries = self.get_logs_by_date_range(start_date, end_date)

        if actor:
            entries = [e for e in entries if e.get("actor") == actor]

        # Build summary
        by_actor: Dict[str, int] = {}
        by_action: Dict[str, int] = {}
        by_result: Dict[str, int] = {}
        by_source: Dict[str, int] = {}

        for entry in entries:
            actor = entry.get("actor", "unknown")
            action = entry.get("action", "unknown")
            result = entry.get("result", "unknown")
            source = entry.get("source", "unknown")

            by_actor[actor] = by_actor.get(actor, 0) + 1
            by_action[action] = by_action.get(action, 0) + 1
            by_result[result] = by_result.get(result, 0) + 1
            if source:
                by_source[source] = by_source.get(source, 0) + 1

        report = {
            "report_period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
            },
            "total_actions": len(entries),
            "by_actor": by_actor,
            "by_action": by_action,
            "by_result": by_result,
            "by_source": by_source,
        }

        if include_details:
            report["entries"] = entries

        if format == "csv":
            # Convert to CSV format
            if entries:
                report["csv"] = self._entries_to_csv(entries)

        return report

    def _entries_to_csv(self, entries: List[Dict[str, Any]]) -> str:
        """Convert entries to CSV format."""
        if not entries:
            return ""

        headers = ["timestamp", "action", "actor", "result", "source", "approval_status"]
        rows = []

        for entry in entries:
            row = [
                entry.get("timestamp", ""),
                entry.get("action", ""),
                entry.get("actor", ""),
                entry.get("result", ""),
                entry.get("source", ""),
                entry.get("approval_status", ""),
            ]
            rows.append(",".join(f'"{v}"' for v in row))

        csv_lines = [",".join(headers)] + rows
        return "\n".join(csv_lines)

    def export_logs(
        self,
        output_path: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> bool:
        """
        Export logs to a file.

        Args:
            output_path: Output file path
            start_date: Start date (defaults to earliest)
            end_date: End date (defaults to today)

        Returns:
            True if successful
        """
        if not start_date:
            start_date = date(2024, 1, 1)
        if not end_date:
            end_date = date.today()

        entries = self.get_logs_by_date_range(start_date, end_date)

        try:
            output = Path(output_path)
            with open(output, 'w') as f:
                json.dump(entries, f, indent=2, default=str)

            logging.info(f"Exported {len(entries)} entries to {output_path}")
            return True

        except Exception as e:
            logging.error(f"Failed to export logs: {e}")
            return False


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Audit Skill Test")
    parser.add_argument("--action", type=str, default="test_action")
    parser.add_argument("--actor", type=str, default="test_actor")
    parser.add_argument("--summary", action="store_true", help="Show summary")
    args = parser.parse_args()

    skill = AuditSkill()

    if args.summary:
        summary = skill.get_summary()
        print(json.dumps(summary, indent=2))
    else:
        entry_id = skill.log_action(
            action=args.action,
            actor=args.actor,
            result="success",
        )
        print(f"Logged entry: {entry_id}")