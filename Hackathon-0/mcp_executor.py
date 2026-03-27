#!/usr/bin/env python3
"""
MCP Executor - Executes external actions via MCP Server.

This module implements the MCP_Executor_Skill for the AI Employee Silver Tier.

Supported actions:
- gmail_send: Send email via Gmail API
- linkedin_post: Post to LinkedIn
- whatsapp_send: Send WhatsApp message
- file_upload: Upload file to storage

Usage:
    from mcp_executor import MCPExecutor
    executor = MCPExecutor()
    result = executor.execute({
        "action": "gmail_send",
        "payload": {...},
        "requires_approval": True,
        "task_id": "task_123"
    })
"""

import os
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger("MCPExecutor")

# Try to import MCP client
try:
    from mcp_client import MCPClient
except ImportError:
    MCPClient = None


# Supported action types
SUPPORTED_ACTIONS = {
    "gmail_send": "Send email via Gmail",
    "linkedin_post": "Post to LinkedIn",
    "whatsapp_send": "Send WhatsApp message",
    "file_upload": "Upload file to storage",
}


@dataclass
class ExecutionResult:
    """Result of MCP action execution."""
    status: str  # success, failed, pending_approval
    action: str
    retries: int
    message: str
    details: Optional[Dict[str, Any]] = None


class MCPExecutor:
    """
    Executes external actions via MCP server.

    Implements the MCP_Executor_Skill with:
    - Approval checking
    - MCP connection management
    - Retry logic (max 3)
    - Structured logging
    """

    MAX_RETRIES = 3
    TIMEOUT_SECONDS = 10

    def __init__(self, vault_path: str = "./AI_Employee_Vault"):
        self.vault_path = Path(vault_path).resolve()
        self.approved_folder = self.vault_path / "Approved"
        self.pending_approval_folder = self.vault_path / "Pending_Approval"
        self.logs_folder = self.vault_path / "Logs"

        # Ensure folders exist
        self.approved_folder.mkdir(parents=True, exist_ok=True)
        self.pending_approval_folder.mkdir(parents=True, exist_ok=True)
        self.logs_folder.mkdir(parents=True, exist_ok=True)

        # Initialize MCP client
        self.mcp_client = None
        if MCPClient:
            self.mcp_client = MCPClient()
            # Try to connect if MCP is enabled
            if self.mcp_client.config.enabled:
                self.mcp_client.connect()

        # Action log file
        self.action_log = self.logs_folder / "actions.log"

    # ------------------------------------------------------------------
    # Main execution
    # ------------------------------------------------------------------

    def execute(self, task: Dict[str, Any]) -> ExecutionResult:
        """
        Execute an MCP action.

        Args:
            task: Task dict with action, payload, requires_approval, task_id

        Returns:
            ExecutionResult with status, action, retries, message, details
        """
        action = task.get("action", "")
        payload = task.get("payload", {})
        requires_approval = task.get("requires_approval", True)
        task_id = task.get("task_id", "unknown")

        self._log_action(action, "START", f"Task: {task_id}")

        # Step 1: Validate action type
        if action not in SUPPORTED_ACTIONS:
            msg = f"Invalid action type: {action}"
            self._log_action(action, "INVALID", msg)
            return ExecutionResult(
                status="failed",
                action=action,
                retries=0,
                message=msg,
                details={"valid_actions": list(SUPPORTED_ACTIONS.keys())}
            )

        # Step 2: Check approval if required
        if requires_approval:
            approval_result = self._check_approval(task_id, action)
            if not approval_result:
                self._log_action(action, "PENDING_APPROVAL", f"Task: {task_id}")
                return ExecutionResult(
                    status="pending_approval",
                    action=action,
                    retries=0,
                    message=f"Task {task_id} requires approval. Moved to Pending_Approval/",
                    details={"task_id": task_id}
                )

        # Step 3: Execute via MCP
        if not self.mcp_client or not self.mcp_client.config.enabled:
            # MCP not available - simulate for testing or return failed
            if os.getenv("MCP_MOCK_MODE", "false").lower() == "true":
                # Mock mode for testing
                return self._mock_execute(action, payload, task_id)
            else:
                msg = "MCP server is not enabled. Set MCP_ENABLED=true in .env"
                self._log_action(action, "FAILED", msg)
                return ExecutionResult(
                    status="failed",
                    action=action,
                    retries=0,
                    message=msg,
                    details={"mcp_enabled": False}
                )

        # Step 4: Execute with retries
        return self._execute_with_retry(action, payload, task_id)

    def _execute_with_retry(
        self,
        action: str,
        payload: Dict[str, Any],
        task_id: str
    ) -> ExecutionResult:
        """Execute MCP action with retry logic."""
        last_error = ""

        for attempt in range(1, self.MAX_RETRIES + 1):
            self._log_action(action, "ATTEMPT", f"Attempt {attempt}/{self.MAX_RETRIES}")

            try:
                # Build MCP request
                mcp_payload = {
                    "action": action,
                    "payload": payload,
                    "task_id": task_id,
                    "timestamp": datetime.now().isoformat(),
                }

                # Send to MCP server
                response = self.mcp_client.send_request(
                    "execute_action",
                    mcp_payload
                )

                if response:
                    self._log_action(action, "SUCCESS", f"Task: {task_id}")
                    return ExecutionResult(
                        status="success",
                        action=action,
                        retries=attempt,
                        message=f"Action {action} completed successfully",
                        details=response
                    )
                else:
                    last_error = "No response from MCP server"

            except Exception as e:
                last_error = str(e)
                self._log_action(action, "RETRY", f"Attempt {attempt} failed: {last_error}")

            # Wait before retry
            if attempt < self.MAX_RETRIES:
                import time
                time.sleep(1)

        # All retries exhausted
        self._log_action(action, "FAILED", f"Task: {task_id} - {last_error}")
        return ExecutionResult(
            status="failed",
            action=action,
            retries=self.MAX_RETRIES,
            message=f"Action failed after {self.MAX_RETRIES} attempts: {last_error}",
            details={"last_error": last_error}
        )

    def _mock_execute(
        self,
        action: str,
        payload: Dict[str, Any],
        task_id: str
    ) -> ExecutionResult:
        """Mock execution for testing without MCP server."""
        self._log_action(action, "MOCK_SUCCESS", f"Task: {task_id}")
        return ExecutionResult(
            status="success",
            action=action,
            retries=0,
            message=f"Mock execution completed for {action}",
            details={"mock_mode": True, "payload": payload}
        )

    # ------------------------------------------------------------------
    # Approval checking
    # ------------------------------------------------------------------

    def _check_approval(self, task_id: str, action: str) -> bool:
        """
        Check if task is approved.

        Looks for approval file in Approved/ folder.
        Approval file naming: APPROVED_{task_id}.md or APPROVED_{action}_{task_id}.md
        """
        # Check for approval file
        approval_patterns = [
            f"APPROVED_{task_id}.md",
            f"APPROVED_{action}_{task_id}.md",
            f"APPROVED_{task_id.split('_')[0]}.md",  # Partial match
        ]

        for pattern in approval_patterns:
            approval_file = self.approved_folder / pattern
            if approval_file.exists():
                self._log_action(action, "APPROVED", f"Found: {pattern}")
                return True

        # Also check if task file exists in Approved folder
        for f in self.approved_folder.glob("APPROVED_*.md"):
            if task_id in f.stem or action in f.stem:
                return True

        return False

    def _move_to_pending_approval(self, task_id: str, action: str) -> None:
        """Move task to Pending_Approval folder."""
        # Find the task file in Needs_Action or In_Progress
        for folder in [self.vault_path / "Needs_Action", self.vault_path / "In_Progress"]:
            if not folder.exists():
                continue
            for f in folder.glob(f"*{task_id}*"):
                try:
                    dest = self.pending_approval_folder / f.name
                    from file_utils import safe_move_file
                    safe_move_file(f, dest)
                    self._log_action(action, "MOVED", f"To Pending_Approval: {f.name}")
                except Exception as e:
                    self._log_action(action, "MOVE_ERROR", str(e))

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------

    def _log_action(self, action: str, status: str, details: str) -> None:
        """Log action to action log file."""
        timestamp = datetime.now().isoformat()
        log_entry = f"[{timestamp}] [{action}] [{status}] [{details}]\n"

        try:
            with open(self.action_log, "a", encoding="utf-8") as f:
                f.write(log_entry)
        except Exception as e:
            logger.error(f"Failed to write action log: {e}")

        # Also log to standard logger
        logger.info(f"[MCPExecutor] [{action}] [{status}] {details}")

    def get_supported_actions(self) -> Dict[str, str]:
        """Return dict of supported action types and descriptions."""
        return SUPPORTED_ACTIONS.copy()

    def get_status(self) -> Dict[str, Any]:
        """Return executor status."""
        mcp_status = None
        if self.mcp_client:
            mcp_status = self.mcp_client.get_status()

        return {
            "supported_actions": list(SUPPORTED_ACTIONS.keys()),
            "max_retries": self.MAX_RETRIES,
            "timeout_seconds": self.TIMEOUT_SECONDS,
            "mcp_status": mcp_status,
        }


# ------------------------------------------------------------------
# CLI for testing
# ------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(description="MCP Executor CLI")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--action", type=str, required=True, choices=list(SUPPORTED_ACTIONS.keys()))
    parser.add_argument("--payload", type=str, help="JSON payload")
    parser.add_argument("--no-approval", action="store_true", help="Skip approval check")
    parser.add_argument("--mock", action="store_true", help="Use mock mode")
    args = parser.parse_args()

    # Enable mock mode if requested
    if args.mock:
        os.environ["MCP_MOCK_MODE"] = "true"

    print(f"MCP Executor Test")
    print(f"=" * 50)

    executor = MCPExecutor(args.vault)
    print(f"Status: {executor.get_status()}")
    print()

    # Build task
    payload = {}
    if args.payload:
        try:
            payload = json.loads(args.payload)
        except json.JSONDecodeError as e:
            print(f"Invalid JSON payload: {e}")
            return 1

    task = {
        "action": args.action,
        "payload": payload,
        "requires_approval": not args.no_approval,
        "task_id": f"test_{args.action}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    }

    print(f"Executing: {task['action']}")
    print(f"Requires approval: {task['requires_approval']}")
    print(f"Task ID: {task['task_id']}")
    print()

    result = executor.execute(task)

    print(f"Result:")
    print(f"  Status: {result.status}")
    print(f"  Action: {result.action}")
    print(f"  Retries: {result.retries}")
    print(f"  Message: {result.message}")
    if result.details:
        print(f"  Details: {result.details}")

    return 0 if result.status == "success" else 1


if __name__ == "__main__":
    exit(main())
