#!/usr/bin/env python3
"""
Error Handling System for AI Employee - Gold Tier.

Provides:
- Retry logic with exponential backoff
- Failure categorization (API, Auth, Logic)
- Graceful degradation with action queuing

Usage:
    from error_handler import (
        retry_with_backoff,
        FailureType,
        FailureCategory,
        ActionQueue,
        handle_failure
    )

    @retry_with_backoff(max_retries=3, base_delay=1.0)
    def my_api_call():
        ...
"""

import os
import json
import time
import logging
import traceback
from pathlib import Path
from datetime import datetime
from enum import Enum
from typing import Callable, Any, Optional, Dict, List
from functools import wraps
from dataclasses import dataclass, field
from queue import Queue, Empty
from threading import Lock

logger = logging.getLogger("ErrorHandler")


class FailureType(Enum):
    """Categories of failures for proper handling."""
    API = "api"           # External API failures (timeout, 5xx, connection)
    AUTH = "auth"         # Authentication/authorization failures (401, 403)
    LOGIC = "logic"       # Logic errors, bugs, validation failures
    TIMEOUT = "timeout"   # Request timeout
    NETWORK = "network"   # Network connectivity issues
    RATE_LIMIT = "rate_limit"  # API rate limiting (429)
    UNKNOWN = "unknown"   # Uncategorized failures


@dataclass
class FailureDetails:
    """Detailed information about a failure."""
    failure_type: FailureType
    message: str
    original_exception: Optional[Exception] = None
    timestamp: datetime = field(default_factory=datetime.now)
    context: Dict[str, Any] = field(default_factory=dict)
    retry_count: int = 0
    recovered: bool = False


class FailureCategory:
    """
    Categorizes failures based on exception type and response codes.

    Methods:
        categorize(exception, response_code=None) -> FailureType
    """

    @staticmethod
    def categorize(
        exception: Optional[Exception] = None,
        response_code: Optional[int] = None,
        error_message: str = ""
    ) -> FailureType:
        """
        Categorize a failure based on exception and/or response code.

        Args:
            exception: The exception that occurred
            response_code: HTTP response code if available
            error_message: Error message string

        Returns:
            FailureType enum value
        """
        # Check HTTP response code first
        if response_code:
            if response_code == 401:
                return FailureType.AUTH
            elif response_code == 403:
                return FailureType.AUTH
            elif response_code == 429:
                return FailureType.RATE_LIMIT
            elif 500 <= response_code < 600:
                return FailureType.API
            elif 400 <= response_code < 500:
                return FailureType.LOGIC

        # Check exception type
        if exception:
            exception_str = str(exception).lower()

            # Network-related exceptions
            if any(x in exception_str for x in ["connection", "network", "dns", "refused"]):
                return FailureType.NETWORK

            # Timeout exceptions
            if any(x in exception_str for x in ["timeout", "timed out", "deadline"]):
                return FailureType.TIMEOUT

            # Auth-related exceptions
            if any(x in exception_str for x in ["auth", "unauthorized", "forbidden", "credential"]):
                return FailureType.AUTH

            # API-related exceptions
            if any(x in exception_str for x in ["api", "server error", "service unavailable"]):
                return FailureType.API

        # Check error message content
        error_lower = error_message.lower()
        if any(x in error_lower for x in ["rate limit", "too many requests", "quota"]):
            return FailureType.RATE_LIMIT

        return FailureType.UNKNOWN


def retry_with_backoff(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    retriable_failures: Optional[List[FailureType]] = None,
    on_retry: Optional[Callable[[Exception, int], None]] = None
):
    """
    Decorator for retrying functions with exponential backoff.

    Args:
        max_retries: Maximum number of retry attempts
        base_delay: Initial delay in seconds
        max_delay: Maximum delay between retries
        exponential_base: Base for exponential backoff calculation
        retriable_failures: List of FailureTypes that should trigger retry
        on_retry: Callback function called on each retry (exception, attempt_number)

    Usage:
        @retry_with_backoff(max_retries=3, base_delay=1.0)
        def my_api_call():
            ...
    """
    if retriable_failures is None:
        retriable_failures = [
            FailureType.API,
            FailureType.TIMEOUT,
            FailureType.NETWORK,
            FailureType.RATE_LIMIT,
        ]

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            last_exception = None

            for attempt in range(1, max_retries + 1):
                try:
                    return func(*args, **kwargs)

                except Exception as e:
                    last_exception = e
                    failure_type = FailureCategory.categorize(exception=e)

                    # Check if this failure type is retriable
                    if failure_type not in retriable_failures:
                        logger.warning(
                            f"Non-retriable failure ({failure_type.value}): {e}"
                        )
                        raise

                    # Check if we've exhausted retries
                    if attempt >= max_retries:
                        logger.error(
                            f"Max retries ({max_retries}) exceeded for {func.__name__}"
                        )
                        raise

                    # Calculate delay with exponential backoff
                    delay = min(base_delay * (exponential_base ** (attempt - 1)), max_delay)
                    logger.warning(
                        f"Retry {attempt}/{max_retries} for {func.__name__} "
                        f"after {delay:.1f}s (failure: {failure_type.value}): {e}"
                    )

                    # Call retry callback if provided
                    if on_retry:
                        on_retry(e, attempt)

                    time.sleep(delay)

            # Should not reach here, but just in case
            if last_exception:
                raise last_exception

        return wrapper
    return decorator


class ActionQueue:
    """
    Queue for storing actions when services fail (graceful degradation).

    When an external service fails, actions are queued and can be
    retried or processed later when the service recovers.

    Usage:
        queue = ActionQueue(vault_path="./AI_Employee_Vault")
        queue.enqueue("send_email", {"to": "user@example.com", "body": "Hello"})
        action = queue.dequeue()
    """

    QUEUE_FILE = "pending_queue.json"

    def __init__(self, vault_path: str = "./AI_Employee_Vault"):
        self.vault_path = Path(vault_path)
        self.queue_dir = self.vault_path / "Needs_Action"
        self.queue_file = self.vault_path / self.QUEUE_FILE
        self._queue: List[Dict[str, Any]] = []
        self._lock = Lock()
        self._load_queue()

    def _load_queue(self) -> None:
        """Load pending actions from file."""
        if self.queue_file.exists():
            try:
                with open(self.queue_file, 'r') as f:
                    self._queue = json.load(f)
                logger.info(f"Loaded {len(self._queue)} pending actions from queue")
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse queue file: {e}")
                self._queue = []

    def _save_queue(self) -> None:
        """Save pending actions to file."""
        try:
            with open(self.queue_file, 'w') as f:
                json.dump(self._queue, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save queue file: {e}")

    def enqueue(
        self,
        action_type: str,
        parameters: Dict[str, Any],
        priority: int = 0,
        max_retries: int = 3
    ) -> str:
        """
        Add an action to the queue.

        Args:
            action_type: Type of action (e.g., "send_email", "post_whatsapp")
            parameters: Action parameters
            priority: Priority (higher = processed first)
            max_retries: Maximum retry attempts

        Returns:
            Action ID
        """
        action_id = f"{action_type}_{datetime.now().strftime('%Y%m%d%H%M%S')}_{len(self._queue)}"

        action = {
            "id": action_id,
            "type": action_type,
            "parameters": parameters,
            "priority": priority,
            "max_retries": max_retries,
            "retry_count": 0,
            "created_at": datetime.now().isoformat(),
            "status": "pending"
        }

        with self._lock:
            self._queue.append(action)
            self._queue.sort(key=lambda x: x.get("priority", 0), reverse=True)
            self._save_queue()

        logger.info(f"Enqueued action: {action_id} ({action_type})")
        return action_id

    def dequeue(self) -> Optional[Dict[str, Any]]:
        """
        Get the next pending action from the queue.

        Returns:
            Action dict or None if queue is empty
        """
        with self._lock:
            for action in self._queue:
                if action.get("status") == "pending":
                    action["status"] = "processing"
                    action["started_at"] = datetime.now().isoformat()
                    self._save_queue()
                    return action

        return None

    def mark_completed(self, action_id: str) -> bool:
        """Mark an action as completed."""
        with self._lock:
            for action in self._queue:
                if action.get("id") == action_id:
                    action["status"] = "completed"
                    action["completed_at"] = datetime.now().isoformat()
                    self._save_queue()
                    logger.info(f"Action completed: {action_id}")
                    return True
        return False

    def mark_failed(
        self,
        action_id: str,
        failure_type: FailureType,
        error_message: str
    ) -> bool:
        """
        Mark an action as failed and increment retry count.

        Returns:
            True if action should be retried, False if max retries exceeded
        """
        with self._lock:
            for action in self._queue:
                if action.get("id") == action_id:
                    action["retry_count"] += 1
                    action["last_error"] = error_message
                    action["last_failure_type"] = failure_type.value

                    if action["retry_count"] >= action.get("max_retries", 3):
                        action["status"] = "failed"
                        action["failed_at"] = datetime.now().isoformat()
                        logger.warning(f"Action failed permanently: {action_id}")
                        self._save_queue()
                        return False
                    else:
                        action["status"] = "pending"
                        action["retry_at"] = datetime.now().isoformat()
                        logger.info(
                            f"Action will retry ({action['retry_count']}/{action['max_retries']}): {action_id}"
                        )
                        self._save_queue()
                        return True
        return False

    def get_pending_count(self) -> int:
        """Get count of pending actions."""
        with self._lock:
            return sum(1 for a in self._queue if a.get("status") == "pending")

    def get_all_pending(self) -> List[Dict[str, Any]]:
        """Get all pending actions."""
        with self._lock:
            return [a for a in self._queue if a.get("status") == "pending"]

    def clear_completed(self, older_than_days: int = 7) -> int:
        """Clear completed actions older than specified days."""
        cutoff = datetime.now().timestamp() - (older_than_days * 86400)
        original_count = len(self._queue)

        with self._lock:
            self._queue = [
                a for a in self._queue
                if a.get("status") != "completed" or
                (a.get("completed_at") and
                 datetime.fromisoformat(a["completed_at"]).timestamp() > cutoff)
            ]
            self._save_queue()

        cleared = original_count - len(self._queue)
        logger.info(f"Cleared {cleared} completed actions from queue")
        return cleared


def handle_failure(
    failure_type: FailureType,
    context: Dict[str, Any],
    action_queue: Optional[ActionQueue] = None,
    default_action: Optional[Callable] = None
) -> bool:
    """
    Handle a failure with appropriate strategy.

    Args:
        failure_type: Type of failure
        context: Context information (action, parameters, etc.)
        action_queue: Optional ActionQueue for graceful degradation
        default_action: Optional fallback action

    Returns:
        True if failure was handled (action queued or recovered)
    """
    logger.error(f"Handling failure: {failure_type.value} - {context.get('error', 'unknown')}")

    # Log the failure for audit
    _log_failure(failure_type, context)

    # Determine handling strategy based on failure type
    if failure_type in [FailureType.API, FailureType.TIMEOUT, FailureType.NETWORK]:
        # Try to queue action for later processing
        if action_queue and context.get("action_type"):
            action_queue.enqueue(
                action_type=context["action_type"],
                parameters=context.get("parameters", {}),
                priority=context.get("priority", 0)
            )
            logger.info(f"Action queued for later: {context.get('action_type')}")
            return True

    elif failure_type == FailureType.AUTH:
        # Auth failures may need human intervention
        logger.error("Authentication failure - may require human intervention")

    elif failure_type == FailureType.RATE_LIMIT:
        # Rate limiting - queue with lower priority
        if action_queue and context.get("action_type"):
            action_queue.enqueue(
                action_type=context["action_type"],
                parameters=context.get("parameters", {}),
                priority=max(0, context.get("priority", 5) - 10)
            )
            logger.info(f"Action requeued with lower priority (rate limited): {context.get('action_type')}")
            return True

    # Try default action if provided
    if default_action:
        try:
            default_action()
            return True
        except Exception as e:
            logger.error(f"Default action also failed: {e}")

    return False


def _log_failure(failure_type: FailureType, context: Dict[str, Any]) -> None:
    """Log failure to audit log."""
    try:
        vault_path = context.get("vault_path", "./AI_Employee_Vault")
        log_dir = Path(vault_path) / "Logs"
        log_dir.mkdir(parents=True, exist_ok=True)

        log_file = log_dir / f"failures_{datetime.now().strftime('%Y-%m-%d')}.json"

        failure_entry = {
            "timestamp": datetime.now().isoformat(),
            "failure_type": failure_type.value,
            "context": context,
        }

        # Append to log file
        existing = []
        if log_file.exists():
            with open(log_file, 'r') as f:
                try:
                    existing = json.load(f)
                except json.JSONDecodeError:
                    existing = []

        existing.append(failure_entry)

        with open(log_file, 'w') as f:
            json.dump(existing, f, indent=2, default=str)

    except Exception as e:
        logger.error(f"Failed to log failure: {e}")


# ------------------------------------------------------------------
# Utility for watchdogs
# ------------------------------------------------------------------

class ServiceHealthTracker:
    """Track health status of external services."""

    def __init__(self, service_name: str):
        self.service_name = service_name
        self.failure_count = 0
        self.last_success: Optional[datetime] = None
        self.last_failure: Optional[datetime] = None
        self.consecutive_failures = 0

    def record_success(self) -> None:
        """Record a successful operation."""
        self.failure_count = 0
        self.consecutive_failures = 0
        self.last_success = datetime.now()

    def record_failure(self, exception: Optional[Exception] = None) -> None:
        """Record a failed operation."""
        self.consecutive_failures += 1
        self.failure_count += 1
        self.last_failure = datetime.now()

        if exception:
            logger.warning(
                f"{self.service_name} failure #{self.consecutive_failures}: {exception}"
            )

    def is_healthy(self, max_consecutive_failures: int = 3) -> bool:
        """Check if service is considered healthy."""
        return self.consecutive_failures < max_consecutive_failures

    def get_status(self) -> Dict[str, Any]:
        """Get current health status."""
        return {
            "service": self.service_name,
            "healthy": self.is_healthy(),
            "consecutive_failures": self.consecutive_failures,
            "total_failures": self.failure_count,
            "last_success": self.last_success.isoformat() if self.last_success else None,
            "last_failure": self.last_failure.isoformat() if self.last_failure else None,
        }


# ------------------------------------------------------------------
# CLI for testing
# ------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(description="Error Handler System Test")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--test-retry", action="store_true", help="Test retry decorator")
    parser.add_argument("--test-queue", action="store_true", help="Test action queue")
    args = parser.parse_args()

    print("Error Handling System Test")
    print("=" * 50)

    # Test FailureCategory
    print("\n1. Testing FailureCategory:")
    test_cases = [
        (None, 401, ""),
        (None, 500, ""),
        (Exception("connection timeout"), None, ""),
        (Exception("rate limit exceeded"), None, ""),
    ]

    for exc, code, msg in test_cases:
        result = FailureCategory.categorize(exc, code, msg)
        print(f"   {code or 'N/A'}: {result.value}")

    # Test retry decorator
    if args.test_retry:
        print("\n2. Testing retry decorator:")

        attempt_count = 0

        @retry_with_backoff(max_retries=3, base_delay=0.5)
        def flaky_function():
            nonlocal attempt_count
            attempt_count += 1
            if attempt_count < 3:
                raise Exception("Simulated failure")
            return "success"

        result = flaky_function()
        print(f"   Result: {result} (attempts: {attempt_count})")

    # Test ActionQueue
    if args.test_queue:
        print("\n3. Testing ActionQueue:")
        queue = ActionQueue(args.vault)

        # Enqueue test actions
        queue.enqueue("send_email", {"to": "test@example.com", "body": "Test"}, priority=5)
        queue.enqueue("post_whatsapp", {"to": "+1234567890", "message": "Test"}, priority=3)

        print(f"   Pending count: {queue.get_pending_count()}")

        # Dequeue
        action = queue.dequeue()
        print(f"   Dequeued: {action['id'] if action else 'None'}")

        # Mark completed
        if action:
            queue.mark_completed(action['id'])
            print(f"   Marked completed")

        print(f"   Remaining pending: {queue.get_pending_count()}")


if __name__ == "__main__":
    main()