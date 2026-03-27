#!/usr/bin/env python3
"""
Base Watcher - Abstract base class for all AI Employee watchers.

This module provides the foundation for the Perception Layer of the AI Employee
architecture. All concrete watchers (Gmail, WhatsApp, FileSystem) inherit from
this base class.

Architecture:
    - Implements the Observer pattern
    - Provides consistent logging and error handling
    - Handles lifecycle management (start, run, stop)
    - Abstract methods for implementation-specific logic

Usage:
    class MyWatcher(BaseWatcher):
        def check_for_updates(self) -> list:
            # Implementation here
            pass

        def create_action_file(self, item) -> Path:
            # Implementation here
            pass
"""

import time
import logging
from pathlib import Path
from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Any, Optional


class BaseWatcher(ABC):
    """
    Abstract base class for all AI Employee watchers.

    Watchers are the "sensory system" of the AI Employee. They monitor external
    sources (email, messaging, files) and create actionable items in the vault
    when new events are detected.

    Attributes:
        vault_path: Path to the Obsidian vault root
        check_interval: Seconds between checks (default: 60)
        needs_action: Path to Needs_Action folder
        logs_path: Path to Logs folder
        logger: Configured logger instance
        is_running: Flag to control the main loop
    """

    def __init__(
        self,
        vault_path: str,
        check_interval: int = 60,
        log_level: int = logging.INFO
    ):
        """
        Initialize the base watcher.

        Args:
            vault_path: Absolute path to Obsidian vault
            check_interval: Seconds between update checks
            log_level: Logging level (default: INFO)
        """
        self.vault_path = Path(vault_path).resolve()
        self.check_interval = check_interval
        self.is_running = False

        # Ensure vault structure exists
        self.needs_action = self.vault_path / 'Needs_Action'
        self.logs_path = self.vault_path / 'Logs'
        self.inbox = self.vault_path / 'Inbox'
        self.done = self.vault_path / 'Done'

        self._ensure_folders()

        # Setup logging
        self.logger = self._setup_logging(log_level)

        # Statistics
        self.items_processed = 0
        self.errors_count = 0
        self.start_time = None

    def _ensure_folders(self) -> None:
        """Create required vault folders if they don't exist."""
        folders = [
            self.needs_action,
            self.logs_path,
            self.inbox,
            self.done,
            self.vault_path / 'Pending_Approval',
            self.vault_path / 'Approved',
            self.vault_path / 'Plans'
        ]
        for folder in folders:
            folder.mkdir(parents=True, exist_ok=True)

    def _setup_logging(self, level: int) -> logging.Logger:
        """Configure structured logging for the watcher."""
        logger = logging.getLogger(self.__class__.__name__)
        logger.setLevel(level)

        if not logger.handlers:
            # Console handler
            console = logging.StreamHandler()
            console.setLevel(level)
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            console.setFormatter(formatter)
            logger.addHandler(console)

            # File handler (to vault logs)
            log_file = self.logs_path / f'{self.__class__.__name__.lower()}_{datetime.now().strftime("%Y%m%d")}.log'
            file_handler = logging.FileHandler(log_file)
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)

        return logger

    @abstractmethod
    def check_for_updates(self) -> List[Any]:
        """
        Check for new items to process.

        Implementations should:
        - Connect to their data source (API, filesystem, etc.)
        - Detect new/updated items since last check
        - Return a list of item dictionaries
        - Handle connection errors gracefully

        Returns:
            List of items requiring action
        """
        pass

    @abstractmethod
    def create_action_file(self, item: Any) -> Path:
        """
        Create a markdown action file in Needs_Action folder.

        Implementations should:
        - Extract relevant data from the item
        - Format as YAML frontmatter + markdown body
        - Use consistent naming convention
        - Return the path to created file

        Args:
            item: The detected item from check_for_updates

        Returns:
            Path to the created action file
        """
        pass

    def pre_check(self) -> bool:
        """
        Hook called before each check cycle.

        Returns:
            True to proceed with check, False to skip this cycle
        """
        return True

    def post_check(self, items: List[Any]) -> None:
        """
        Hook called after each check cycle.

        Args:
            items: The items that were found (may be empty)
        """
        pass

    def run(self) -> None:
        """
        Main watcher loop - runs until interrupted.

        This method:
        1. Calls pre_check() before each cycle
        2. Calls check_for_updates() to find new items
        3. Creates action files for each item
        4. Calls post_check() after processing
        5. Waits for check_interval seconds
        6. Repeats until stop() is called

        To stop gracefully, call stop() from another thread or
        send SIGINT (Ctrl+C).
        """
        self.is_running = True
        self.start_time = datetime.now()

        self.logger.info(
            f"Starting {self.__class__.__name__} "
            f"(vault: {self.vault_path}, interval: {self.check_interval}s)"
        )

        try:
            while self.is_running:
                cycle_start = time.time()

                try:
                    # Pre-check hook
                    if not self.pre_check():
                        self.logger.debug("Pre-check returned False, skipping cycle")
                        continue

                    # Check for updates
                    items = self.check_for_updates()

                    if items:
                        self.logger.info(f"Found {len(items)} new item(s)")

                        for item in items:
                            try:
                                action_path = self.create_action_file(item)
                                self.items_processed += 1
                                self.logger.info(f"Created action file: {action_path.name}")
                            except Exception as e:
                                self.errors_count += 1
                                self.logger.error(f"Failed to create action file: {e}")

                    # Post-check hook
                    self.post_check(items)

                except Exception as e:
                    self.errors_count += 1
                    self.logger.error(f"Error in check cycle: {e}", exc_info=True)

                # Calculate sleep time (account for processing time)
                elapsed = time.time() - cycle_start
                sleep_time = max(0, self.check_interval - elapsed)

                if sleep_time > 0 and self.is_running:
                    time.sleep(sleep_time)

        except KeyboardInterrupt:
            self.logger.info("Received interrupt signal, shutting down...")
        finally:
            self.shutdown()

    def stop(self) -> None:
        """Signal the watcher to stop at the end of the current cycle."""
        self.logger.info("Stop signal received")
        self.is_running = False

    def shutdown(self) -> None:
        """
        Cleanup method called when watcher stops.

        Override to implement custom cleanup (close connections, etc.)
        """
        runtime = datetime.now() - self.start_time if self.start_time else None

        self.logger.info(
            f"Watcher stopped. Runtime: {runtime}, "
            f"Items processed: {self.items_processed}, "
            f"Errors: {self.errors_count}"
        )

    def get_stats(self) -> dict:
        """Return current watcher statistics."""
        runtime = None
        if self.start_time:
            runtime = (datetime.now() - self.start_time).total_seconds()

        return {
            'watcher_type': self.__class__.__name__,
            'is_running': self.is_running,
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'runtime_seconds': runtime,
            'items_processed': self.items_processed,
            'errors_count': self.errors_count,
            'vault_path': str(self.vault_path),
            'check_interval': self.check_interval
        }
