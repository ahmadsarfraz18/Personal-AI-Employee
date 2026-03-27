#!/usr/bin/env python3
"""
AI Employee Scheduler - Automated task processing.

This script runs the AI Employee workflow:
1. Check Inbox for new tasks
2. Run task-planner to create execution plans
3. Process tasks through the orchestrator

Usage:
    python scripts/run_ai_employee.py --mode once      # Single run
    python scripts/run_ai_employee.py --mode continuous --interval 300  # Continuous (default: 5 min)
"""

import os
import sys
import time
import argparse
import logging
import subprocess
from pathlib import Path
from datetime import datetime
from typing import List, Optional

# Base path
BASE_DIR = Path(__file__).resolve().parent.parent
VAULT_PATH = BASE_DIR / "AI_Employee_Vault"
LOG_PATH = BASE_DIR / "AI_Employee_Vault" / "Logs"

# Configure logging
LOG_FILE = LOG_PATH / f"scheduler_{datetime.now().strftime('%Y%m%d')}.log"


def setup_logging(verbose: bool = False) -> logging.Logger:
    """Configure logging to file and console."""
    LOG_PATH.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("AIEmployeeScheduler")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)

    # File handler
    file_handler = logging.FileHandler(LOG_FILE)
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    file_handler.setFormatter(file_formatter)

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter("%(asctime)s - %(message)s", datefmt="%H:%M:%S")
    console_handler.setFormatter(console_formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


def load_env() -> None:
    """Load environment variables from .env file."""
    env_file = BASE_DIR / ".env"
    if env_file.exists():
        with open(env_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, val = line.split("=", 1)
                    os.environ.setdefault(key.strip(), val.strip())


def check_inbox() -> List[Path]:
    """Check Inbox for new task files."""
    inbox = VAULT_PATH / "Inbox"
    if not inbox.exists():
        return []

    tasks = list(inbox.glob("*.md")) + list(inbox.glob("*.txt"))
    return sorted(tasks)


def run_task_planner(task_file: Optional[Path] = None) -> bool:
    """Run the task-planner skill on a task file."""
    logger = logging.getLogger("AIEmployeeScheduler")

    # Use the task-planner skill from the vault
    # For now, we'll use the orchestrator to process tasks
    try:
        result = subprocess.run(
            [sys.executable, str(BASE_DIR / "orchestrator.py"), "--once", "--vault", str(VAULT_PATH)],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(BASE_DIR)
        )

        if result.returncode == 0:
            logger.info("Orchestrator completed successfully")
            return True
        else:
            logger.warning(f"Orchestrator returned: {result.stderr}")
            return False

    except subprocess.TimeoutExpired:
        logger.error("Orchestrator timed out")
        return False
    except Exception as e:
        logger.error(f"Error running orchestrator: {e}")
        return False


def run_file_watcher() -> bool:
    """Process files from Inbox using FileSystemWatcher logic."""
    logger = logging.getLogger("AIEmployeeScheduler")

    inbox = VAULT_PATH / "Inbox"
    needs_action = VAULT_PATH / "Needs_Action"

    if not inbox.exists():
        return True

    processed = 0
    for task_file in inbox.glob("*.md"):
        try:
            # Read task content
            content = task_file.read_text(encoding="utf-8")

            # Extract frontmatter
            frontmatter = extract_frontmatter(content)

            # Determine source
            source = frontmatter.get("source", "filesystem")

            # Create action file in Needs_Action
            dest = needs_action / f"{source.upper()}_{task_file.name}"

            # Handle duplicate names
            counter = 1
            while dest.exists():
                dest = needs_action / f"{source.upper()}_{task_file.stem}_{counter}.md"
                counter += 1

            # Move file
            task_file.rename(dest)
            logger.info(f"Moved {task_file.name} -> Needs_Action/")
            processed += 1

        except Exception as e:
            logger.error(f"Error processing {task_file.name}: {e}")

    if processed > 0:
        logger.info(f"Processed {processed} task(s) from Inbox")

    return True


def extract_frontmatter(content: str) -> dict:
    """Extract YAML frontmatter from markdown."""
    import re

    fm = {}
    match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
    if match:
        for line in match.group(1).splitlines():
            if ":" in line:
                key, val = line.split(":", 1)
                fm[key.strip()] = val.strip()
    return fm


def run_once() -> int:
    """Run a single cycle of the AI Employee."""
    logger = logging.getLogger("AIEmployeeScheduler")

    logger.info("=" * 50)
    logger.info("AI Employee Scheduler - Single Run")
    logger.info("=" * 50)

    # Step 1: Check Inbox
    logger.info("Checking Inbox...")
    inbox_tasks = check_inbox()
    logger.info(f"Found {len(inbox_tasks)} task(s) in Inbox")

    # Step 2: Process files from Inbox
    if inbox_tasks:
        logger.info("Processing Inbox files...")
        run_file_watcher()

    # Step 3: Run orchestrator (task-planner + execution)
    logger.info("Running orchestrator...")
    success = run_task_planner()

    if success:
        logger.info("Scheduler cycle completed successfully")
        return 0
    else:
        logger.warning("Scheduler cycle completed with warnings")
        return 1


def run_continuous(interval: int = 300) -> None:
    """Run the scheduler continuously."""
    logger = logging.getLogger("AIEmployeeScheduler")

    logger.info("=" * 50)
    logger.info(f"AI Employee Scheduler - Continuous Mode")
    logger.info(f"Interval: {interval} seconds ({interval // 60} minutes)")
    logger.info("=" * 50)
    logger.info("Press Ctrl+C to stop")

    try:
        while True:
            run_once()
            logger.info(f"Next run in {interval} seconds...")
            time.sleep(interval)
    except KeyboardInterrupt:
        logger.info("Scheduler stopped by user")


def main():
    parser = argparse.ArgumentParser(description="AI Employee Scheduler")
    parser.add_argument(
        "--mode",
        choices=["once", "continuous"],
        default="once",
        help="Run mode: once or continuous"
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=300,
        help="Interval in seconds for continuous mode (default: 300 = 5 minutes)"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging"
    )
    args = parser.parse_args()

    global logger
    logger = setup_logging(args.verbose)

    # Load environment
    load_env()

    # Validate vault exists
    if not VAULT_PATH.exists():
        logger.error(f"Vault not found: {VAULT_PATH}")
        logger.error("Run setup_check.py first to create the vault")
        return 1

    # Run based on mode
    if args.mode == "once":
        return run_once()
    else:
        run_continuous(args.interval)
        return 0


if __name__ == "__main__":
    sys.exit(main())
