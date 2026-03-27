#!/usr/bin/env python3
"""
Human Approval Gatekeeper - Governance layer for sensitive actions.

This module implements the Human_Approval_Gatekeeper_Skill for the AI Employee
Silver Tier, ensuring all sensitive actions require human approval.

Usage:
    from approval_gatekeeper import ApprovalGatekeeper
    gatekeeper = ApprovalGatekeeper()
    result = gatekeeper.check_approval({
        "task_id": "task_123",
        "action": "gmail_send",
        "payload": {...},
        "priority": "high",
        "source_content": "Please send the invoice..."
    })
"""

import os
import json
import logging
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger("ApprovalGatekeeper")


# Sensitive action types requiring approval
SENSITIVE_ACTIONS = {
    "gmail_send": "Send email",
    "linkedin_post": "Post to LinkedIn",
    "whatsapp_send": "Send WhatsApp message",
    "file_upload": "Upload file",
    "delete_operation": "Delete operation",
    "financial_transaction": "Financial transaction",
}

# Sensitive keywords (case-insensitive)
SENSITIVE_KEYWORDS = {
    "payment", "contract", "legal", "terminate",
    "confidential", "invoice", "salary", "budget",
    "hire", "fire", "termination", "offer",
    "negotiate", "agreement", "lawsuit", "settlement",
}

# Default timeout for approval (24 hours)
DEFAULT_TIMEOUT_HOURS = 24


@dataclass
class ApprovalResult:
    """Result of approval check."""
    status: str  # approved, rejected, pending, timeout
    task_id: str
    requires_execution: bool
    reason: str
    approval_metadata: Dict[str, Any]


class ApprovalGatekeeper:
    """
    Gatekeeper for human approval of sensitive actions.

    Implements the Human_Approval_Gatekeeper_Skill with:
    - Sensitive action detection
    - Keyword-based detection
    - Priority-based detection
    - Approval workflow management
    - Logging to approvals.log
    """

    def __init__(
        self,
        vault_path: str = "./AI_Employee_Vault",
        timeout_hours: int = DEFAULT_TIMEOUT_HOURS,
    ):
        self.vault_path = Path(vault_path).resolve()
        self.timeout_hours = timeout_hours

        # Folder paths
        self.needs_action = self.vault_path / "Needs_Action"
        self.in_progress = self.vault_path / "In_Progress"
        self.pending_approval = self.vault_path / "Pending_Approval"
        self.approved = self.vault_path / "Approved"
        self.rejected = self.vault_path / "Rejected"
        self.logs_folder = self.vault_path / "Logs"

        # Ensure folders exist
        for folder in [self.pending_approval, self.approved, self.rejected, self.logs_folder]:
            folder.mkdir(parents=True, exist_ok=True)

        # Approval log
        self.approval_log = self.logs_folder / "approvals.log"

    # ------------------------------------------------------------------
    # Main approval check
    # ------------------------------------------------------------------

    def check_approval(self, task: Dict[str, Any]) -> ApprovalResult:
        """
        Check if task requires approval and validate approval status.

        Args:
            task: Task dict with task_id, action, payload, priority, source_content

        Returns:
            ApprovalResult with status, task_id, requires_execution, reason, metadata
        """
        task_id = task.get("task_id", "unknown")
        action = task.get("action", "")
        priority = task.get("priority", "medium").lower()
        source_content = task.get("source_content", "").lower()

        self._log_approval(task_id, "CHECK", f"Checking approval for {action}")

        # Check if approval should be skipped (for testing/non-production)
        if task.get("skip_approval", False):
            self._log_approval(task_id, "SKIPPED", "Approval explicitly skipped")
            return ApprovalResult(
                status="approved",
                task_id=task_id,
                requires_execution=True,
                reason="Approval skipped via skip_approval flag",
                approval_metadata={"skipped": True}
            )

        # Step 1: Detect if approval is required
        requires_approval = self._detect_sensitivity(action, priority, source_content)

        if not requires_approval:
            self._log_approval(task_id, "AUTO_APPROVED", "Non-sensitive action")
            return ApprovalResult(
                status="approved",
                task_id=task_id,
                requires_execution=True,
                reason="Action does not require human approval",
                approval_metadata={"auto_approved": True}
            )

        # Step 2: Check existing approval status
        approval_status = self._check_approval_status(task_id, action)

        if approval_status == "approved":
            self._log_approval(task_id, "APPROVED", "Human approved")
            return ApprovalResult(
                status="approved",
                task_id=task_id,
                requires_execution=True,
                reason="Human approved the action",
                approval_metadata={"decision": "approved"}
            )

        elif approval_status == "rejected":
            self._log_approval(task_id, "REJECTED", "Human rejected")
            return ApprovalResult(
                status="rejected",
                task_id=task_id,
                requires_execution=False,
                reason="Human rejected the action",
                approval_metadata={"decision": "rejected"}
            )

        elif approval_status == "pending":
            # Step 3: Request approval by moving to Pending_Approval
            self._request_approval(task, action)
            self._log_approval(task_id, "PENDING", "Approval pending")
            return ApprovalResult(
                status="pending",
                task_id=task_id,
                requires_execution=False,
                reason="Moved to Pending_Approval, waiting for human decision",
                approval_metadata={
                    "requested_at": datetime.now().isoformat(),
                    "timeout_hours": self.timeout_hours
                }
            )

        else:  # timeout
            self._log_approval(task_id, "TIMEOUT", f"No decision within {self.timeout_hours}h")
            return ApprovalResult(
                status="timeout",
                task_id=task_id,
                requires_execution=False,
                reason=f"No approval decision within {self.timeout_hours} hours",
                approval_metadata={"timeout_hours": self.timeout_hours}
            )

    # ------------------------------------------------------------------
    # Sensitivity detection
    # ------------------------------------------------------------------

    def _detect_sensitivity(
        self,
        action: str,
        priority: str,
        source_content: str
    ) -> bool:
        """Detect if the task requires human approval."""
        # Check action type
        if action in SENSITIVE_ACTIONS:
            self._log_approval("", "DETECT", f"Sensitive action: {action}")
            return True

        # Check priority
        if priority == "high":
            self._log_approval("", "DETECT", "High priority task")
            return True

        # Check keywords
        content_lower = source_content.lower()
        for keyword in SENSITIVE_KEYWORDS:
            if keyword in content_lower:
                self._log_approval("", "DETECT", f"Sensitive keyword: {keyword}")
                return True

        return False

    # ------------------------------------------------------------------
    # Approval status checking
    # ------------------------------------------------------------------

    def _check_approval_status(self, task_id: str, action: str) -> str:
        """
        Check current approval status.

        Returns:
            "approved" - task approved
            "rejected" - task rejected
            "pending" - awaiting decision
            "timeout" - no decision within timeout
        """
        # Check Approved/ folder
        for f in self.approved.glob(f"APPROVED_*.md"):
            if task_id in f.stem or action in f.stem:
                return "approved"

        # Check Rejected/ folder
        for f in self.rejected.glob(f"REJECTED_*.md"):
            if task_id in f.stem or action in f.stem:
                return "rejected"

        # Check Pending_Approval/ folder for timeout
        for f in self.pending_approval.glob(f"*_{task_id}*.md"):
            # Check if file has been there too long
            file_time = datetime.fromtimestamp(f.stat().st_mtime)
            if datetime.now() - file_time > timedelta(hours=self.timeout_hours):
                return "timeout"
        for f in self.pending_approval.glob(f"*.md"):
            # Check metadata for timeout
            try:
                content = f.read_text()
                if f"Requested_At:" in content:
                    # Try to extract timestamp
                    for line in content.splitlines():
                        if "Requested_At:" in line:
                            try:
                                timestamp_str = line.split("Requested_At:")[1].strip()
                                requested_at = datetime.fromisoformat(timestamp_str)
                                if datetime.now() - requested_at > timedelta(hours=self.timeout_hours):
                                    return "timeout"
                            except:
                                pass
            except:
                pass

        # Check if already in Pending_Approval
        for f in self.pending_approval.glob("*.md"):
            if task_id in f.stem:
                return "pending"

        return "pending"  # Default to pending if not found

    # ------------------------------------------------------------------
    # Approval request workflow
    # ------------------------------------------------------------------

    def _request_approval(self, task: Dict[str, Any], action: str) -> None:
        """Move task to Pending_Approval and add metadata."""
        task_id = task.get("task_id", "unknown")

        # Find task file
        task_file = None
        for folder in [self.needs_action, self.in_progress]:
            if not folder.exists():
                continue
            for f in folder.glob(f"*{task_id}*"):
                task_file = f
                break
            if task_file:
                break

        if not task_file:
            # Create a new task file
            task_file = self.pending_approval / f"PENDING_{task_id}.md"
            content = self._build_pending_content(task, action)
            task_file.write_text(content, encoding="utf-8")
            self._log_approval(task_id, "CREATED", f"Created: {task_file.name}")
            return

        # Move to Pending_Approval
        try:
            from file_utils import safe_move_file
            dest = self.pending_approval / task_file.name

            # Add approval metadata to file
            approval_content = self._build_pending_content(task, action)
            existing_content = task_file.read_text(encoding="utf-8")
            combined_content = existing_content + "\n\n" + approval_content

            dest.write_text(combined_content, encoding="utf-8")
            # Remove original
            if task_file.exists():
                task_file.unlink()

            self._log_approval(task_id, "MOVED", f"To Pending_Approval: {dest.name}")
        except Exception as e:
            self._log_approval(task_id, "ERROR", f"Failed to move: {e}")
            # Fallback: create new file
            task_file = self.pending_approval / f"PENDING_{task_id}.md"
            task_file.write_text(self._build_pending_content(task, action), encoding="utf-8")

    def _build_pending_content(self, task: Dict[str, Any], action: str) -> str:
        """Build approval request metadata block."""
        reason = self._get_approval_reason(task, action)

        return f"""---

## Approval Request

Approval_Status: Pending
Requested_At: {datetime.now().isoformat()}
Requested_By: AI_Employee
Reason: {reason}
Action_Type: {task.get('action', 'unknown')}
Priority: {task.get('priority', 'medium')}
Task_ID: {task.get('task_id', 'unknown')}

### Instructions for Approver

This task requires human approval before execution.

To approve:
1. Move this file to the Approved/ folder
2. Rename file to: APPROVED_{task.get('task_id', 'task')}.md

To reject:
1. Move this file to the Rejected/ folder
2. Rename file to: REJECTED_{task.get('task_id', 'task')}.md
"""

    def _get_approval_reason(self, task: Dict[str, Any], action: str) -> str:
        """Determine why approval is required."""
        reasons = []

        if action in SENSITIVE_ACTIONS:
            reasons.append(f"Sensitive action: {SENSITIVE_ACTIONS.get(action, action)}")

        priority = task.get("priority", "").lower()
        if priority == "high":
            reasons.append("High priority task")

        source_content = task.get("source_content", "").lower()
        found_keywords = [kw for kw in SENSITIVE_KEYWORDS if kw in source_content]
        if found_keywords:
            reasons.append(f"Sensitive keywords: {', '.join(found_keywords)}")

        return "; ".join(reasons) if reasons else "General sensitive action"

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------

    def _log_approval(self, task_id: str, status: str, details: str) -> None:
        """Log approval event to approvals.log."""
        timestamp = datetime.now().isoformat()
        log_entry = f"[{timestamp}] [{task_id}] [{status}] [{details}]\n"

        try:
            with open(self.approval_log, "a", encoding="utf-8") as f:
                f.write(log_entry)
        except Exception as e:
            logger.error(f"Failed to write approval log: {e}")

        logger.info(f"[ApprovalGatekeeper] [{task_id}] [{status}] {details}")

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    def get_status(self) -> Dict[str, Any]:
        """Return gatekeeper status."""
        pending_count = len(list(self.pending_approval.glob("*.md"))) if self.pending_approval.exists() else 0
        approved_count = len(list(self.approved.glob("APPROVED_*.md"))) if self.approved.exists() else 0
        rejected_count = len(list(self.rejected.glob("REJECTED_*.md"))) if self.rejected.exists() else 0

        return {
            "sensitive_actions": list(SENSITIVE_ACTIONS.keys()),
            "sensitive_keywords": list(SENSITIVE_KEYWORDS),
            "timeout_hours": self.timeout_hours,
            "pending_count": pending_count,
            "approved_count": approved_count,
            "rejected_count": rejected_count,
        }


# ------------------------------------------------------------------
# CLI for testing
# ------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(description="Approval Gatekeeper CLI")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--action", type=str, required=True)
    parser.add_argument("--priority", type=str, default="medium")
    parser.add_argument("--content", type=str, default="")
    parser.add_argument("--skip", action="store_true", help="Skip approval check")
    args = parser.parse_args()

    print("=" * 50)
    print("Human Approval Gatekeeper Test")
    print("=" * 50)

    gatekeeper = ApprovalGatekeeper(args.vault)
    print(f"Status: {gatekeeper.get_status()}")
    print()

    task = {
        "task_id": f"test_{args.action}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
        "action": args.action,
        "payload": {},
        "priority": args.priority,
        "source_content": args.content,
        "skip_approval": args.skip,
    }

    print(f"Task: {task['task_id']}")
    print(f"Action: {task['action']}")
    print(f"Priority: {task['priority']}")
    print(f"Skip Approval: {task['skip_approval']}")
    print()

    result = gatekeeper.check_approval(task)

    print(f"Result:")
    print(f"  Status: {result.status}")
    print(f"  Requires Execution: {result.requires_execution}")
    print(f"  Reason: {result.reason}")
    print(f"  Metadata: {result.approval_metadata}")

    return 0


if __name__ == "__main__":
    exit(main())
