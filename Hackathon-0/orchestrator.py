#!/usr/bin/env python3
"""
Orchestrator - Central coordination for AI Employee (Silver Tier).

Full multi-channel integration with:
- Gmail watcher
- LinkedIn watcher
- WhatsApp watcher
- Task logging
- Vault integration

Usage:
    python orchestrator.py --vault ./AI_Employee_Vault
    python orchestrator.py --vault ./AI_Employee_Vault --live
    python orchestrator.py --vault ./AI_Employee_Vault --watchers-only  # Only run watchers
"""

import os
import sys
import json
import time
import signal
import logging
import threading
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Set
from dataclasses import dataclass, asdict
from enum import Enum

# Import existing modules
from file_utils import safe_move_file

# Import watchers
from gmail_watcher import GmailWatcher
from linkedin_watcher import LinkedInWatcher
from whatsapp_watcher import WhatsAppWatcher

# Import skills
from skills.gmail_reader_skill import GmailReaderSkill
from skills.linkedin_notifier_skill import LinkedInNotifierSkill
from skills.whatsapp_listener_skill import WhatsAppListenerSkill
from skills.task_logger_skill import TaskLoggerSkill


class TaskState(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class Task:
    id: str
    type: str
    source: str
    source_file: Path
    action_file: Path
    state: TaskState
    created_at: datetime
    updated_at: datetime
    priority: str = "medium"
    detected_skill: str = ""
    agent_used: str = ""
    skill_used: str = ""
    error_message: Optional[str] = None


class AIEmployeeOrchestrator:
    """
    Full Silver Tier Orchestrator with multi-channel integration.
    """

    def __init__(
        self,
        vault_path: str,
        claude_code_path: str = "claude",
        dry_run: bool = True,
        max_iterations: int = 10,
        enable_watchers: bool = True,
    ):
        self.vault_path = Path(vault_path).resolve()
        self.claude_code_path = claude_code_path
        self.dry_run = dry_run
        self.max_iterations = max_iterations
        self.enable_watchers = enable_watchers

        # Folder paths
        self.inbox = self.vault_path / "Inbox"
        self.needs_action = self.vault_path / "Needs_Action"
        self.in_progress = self.vault_path / "In_Progress"
        self.done = self.vault_path / "Done"
        self.pending_approval = self.vault_path / "Pending_Approval"
        self.approved = self.vault_path / "Approved"
        self.plans = self.vault_path / "Plans"
        self.logs = self.vault_path / "Logs"

        # Additional vault folders
        self.tasks = self.vault_path / "tasks"
        self.events = self.vault_path / "events"
        self.reports = self.vault_path / "reports"

        self._ensure_structure()
        self.logger = self._setup_logging()

        # State tracking
        self.is_running = False
        self.current_tasks: Dict[str, Task] = {}
        self.processed_today: Set[str] = set()

        # Metrics
        self.metrics = {
            "total_processed": 0,
            "completed": 0,
            "failed": 0,
            "channels": {"gmail": 0, "whatsapp": 0, "linkedin": 0, "filesystem": 0},
            "agents": {},
            "skills": {},
        }

        self._load_metrics()

        # Skills
        self.gmail_skill = GmailReaderSkill(vault_path=str(self.vault_path))
        self.linkedin_skill = LinkedInNotifierSkill(vault_path=str(self.vault_path))
        self.whatsapp_skill = WhatsAppListenerSkill(vault_path=str(self.vault_path))
        self.logger_skill = TaskLoggerSkill(vault_path=str(self.vault_path))

        # Watchers
        self.watchers = {}
        if self.enable_watchers:
            self._init_watchers()

        # Agent router (lazy load)
        self._router = None

        # Signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        self.logger.info(f"Orchestrator initialized (vault: {self.vault_path})")
        if dry_run:
            self.logger.info("DRY RUN MODE - No Claude CLI execution")

    @property
    def router(self):
        """Lazy-load the AgentRouter."""
        if self._router is None:
            try:
                from agent_router import AgentRouter
                self._router = AgentRouter(
                    vault_path=str(self.vault_path),
                    claude_cmd=self.claude_code_path,
                )
            except Exception as e:
                self.logger.warning(f"Could not load AgentRouter: {e}")
        return self._router

    def _ensure_structure(self) -> None:
        """Ensure vault structure exists."""
        folders = [
            self.inbox, self.needs_action, self.in_progress, self.done,
            self.pending_approval, self.approved, self.plans, self.logs,
            self.vault_path / "Skills",
            self.vault_path / "Agents",
            self.tasks,
            self.events,
            self.reports,
        ]
        for folder in folders:
            folder.mkdir(parents=True, exist_ok=True)

        # Create inbox subfolders
        for sub in ["gmail", "whatsapp", "linkedin"]:
            (self.inbox / sub).mkdir(parents=True, exist_ok=True)

    def _setup_logging(self) -> logging.Logger:
        """Setup logging."""
        logger_inst = logging.getLogger("Orchestrator")
        logger_inst.setLevel(logging.INFO)

        if not logger_inst.handlers:
            console = logging.StreamHandler()
            console.setLevel(logging.INFO)
            formatter = logging.Formatter(
                "%(asctime)s - %(levelname)s - %(message)s"
            )
            console.setFormatter(formatter)
            logger_inst.addHandler(console)

            log_file = self.logs / f"orchestrator_{datetime.now().strftime('%Y%m%d')}.log"
            file_handler = logging.FileHandler(log_file)
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(formatter)
            logger_inst.addHandler(file_handler)

        return logger_inst

    def _init_watchers(self) -> None:
        """Initialize watchers based on available credentials."""
        # Gmail watcher
        gmail_address = os.getenv("GMAIL_ADDRESS")
        gmail_password = os.getenv("GMAIL_APP_PASSWORD")
        if gmail_address and gmail_password:
            try:
                self.watchers["gmail"] = GmailWatcher(
                    vault_path=str(self.vault_path),
                    check_interval=int(os.getenv("GMAIL_CHECK_INTERVAL", "120")),
                )
                self.logger.info("Gmail watcher enabled")
            except Exception as e:
                self.logger.warning(f"Could not initialize Gmail watcher: {e}")

        # LinkedIn watcher
        li_at = os.getenv("LINKEDIN_LI_AT")
        if li_at:
            try:
                self.watchers["linkedin"] = LinkedInWatcher(
                    vault_path=str(self.vault_path),
                    check_interval=int(os.getenv("LINKEDIN_CHECK_INTERVAL", "300")),
                    api_mode=True,
                    li_at_cookie=li_at,
                )
                self.logger.info("LinkedIn watcher enabled (API mode)")
            except Exception as e:
                self.logger.warning(f"Could not initialize LinkedIn watcher: {e}")

        # WhatsApp watcher (file-drop or webhook)
        wa_webhook = os.getenv("WHATSAPP_WEBHOOK", "false").lower() == "true"
        try:
            self.watchers["whatsapp"] = WhatsAppWatcher(
                vault_path=str(self.vault_path),
                check_interval=int(os.getenv("WHATSAPP_CHECK_INTERVAL", "60")),
                webhook_mode=wa_webhook,
            )
            self.logger.info(f"WhatsApp watcher enabled (mode: {'webhook' if wa_webhook else 'file-drop'})")
        except Exception as e:
            self.logger.warning(f"Could not initialize WhatsApp watcher: {e}")

    def _signal_handler(self, signum, frame):
        self.logger.info(f"Received signal {signum}, shutting down...")
        self.is_running = False

    def _metrics_file(self) -> Path:
        return self.logs / "orchestrator_metrics.json"

    def _load_metrics(self) -> None:
        """Load metrics from disk."""
        mf = self._metrics_file()
        if mf.exists():
            try:
                with open(mf, "r") as f:
                    saved = json.load(f)
                self.metrics["total_processed"] = saved.get("total_processed", 0)
                self.metrics["completed"] = saved.get("completed", 0)
                self.metrics["failed"] = saved.get("failed", 0)
                for ch in self.metrics["channels"]:
                    self.metrics["channels"][ch] = saved.get("channels", {}).get(ch, 0)
                self.metrics["agents"] = saved.get("agents", {})
                self.metrics["skills"] = saved.get("skills", {})
            except Exception:
                pass

    def _save_metrics(self) -> None:
        """Save metrics to disk."""
        mf = self._metrics_file()
        try:
            with open(mf, "w") as f:
                json.dump(self.metrics, f, indent=2)
        except Exception as e:
            self.logger.error(f"Failed to save metrics: {e}")

    def scan_for_work(self) -> List[Path]:
        """Scan for work items."""
        work_items = []

        # Approved folder first
        if self.approved.exists():
            for f in sorted(self.approved.glob("*.md")):
                if f.name not in self.processed_today:
                    work_items.append(f)

        # Needs_Action folder
        if self.needs_action.exists():
            for f in sorted(self.needs_action.glob("*.md")):
                if f.name not in self.processed_today:
                    in_prog = self.in_progress / f.name
                    if not in_prog.exists():
                        work_items.append(f)

        return work_items

    def claim_task(self, action_file: Path) -> Optional[Task]:
        """Claim a task."""
        task_id = f"{action_file.stem}_{datetime.now().strftime('%H%M%S')}"
        dest = self.in_progress / action_file.name

        try:
            if not safe_move_file(action_file, dest):
                return None

            fm = self._extract_frontmatter(dest)

            task = Task(
                id=task_id,
                type=fm.get("type", self._extract_type(dest)),
                source=fm.get("source", fm.get("Source", "filesystem")),
                source_file=action_file,
                action_file=dest,
                state=TaskState.IN_PROGRESS,
                created_at=datetime.now(),
                updated_at=datetime.now(),
                priority=fm.get("priority", fm.get("Priority", "medium")),
                detected_skill=fm.get("detected_skill", fm.get("Detected_Skill", "")),
            )

            self.current_tasks[task_id] = task

            # Log task creation
            self.logger_skill.log_task(
                task_id=task_id,
                task_type=task.type,
                source=task.source,
                status="created",
            )

            self.logger.info(f"Claimed task: {action_file.name} (source={task.source})")
            return task

        except Exception as e:
            self.logger.error(f"Failed to claim {action_file.name}: {e}")
            return None

    def _extract_frontmatter(self, file_path: Path) -> Dict[str, str]:
        """Extract YAML frontmatter."""
        import re
        fm: Dict[str, str] = {}
        try:
            content = file_path.read_text(encoding="utf-8")
            match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
            if match:
                for line in match.group(1).splitlines():
                    if ":" in line:
                        key, val = line.split(":", 1)
                        fm[key.strip()] = val.strip().strip('"').strip("'")
        except Exception:
            pass
        return fm

    def _extract_type(self, file_path: Path) -> str:
        """Extract task type from file."""
        try:
            content = file_path.read_text(encoding="utf-8")
            for line in content.split("\n")[:20]:
                if line.startswith("type:"):
                    return line.split(":", 1)[1].strip()
        except Exception:
            pass
        return "unknown"

    def process_task(self, task: Task) -> bool:
        """Process a single task."""
        self.logger.info(f"Processing task: {task.id} (skill={task.detected_skill})")

        try:
            if self.router:
                result = self.router.route_and_execute(
                    task_file=task.action_file,
                    dry_run=self.dry_run,
                )

                task.agent_used = result.agent_name
                task.skill_used = result.skill_name
                success = result.success
            else:
                # No router - just mark as completed
                success = True
                task.agent_used = "system"
                task.skill_used = task.detected_skill

            if success:
                done_path = self.done / task.action_file.name
                if safe_move_file(task.action_file, done_path):
                    task.action_file = done_path
                    task.state = TaskState.COMPLETED
                    task.updated_at = datetime.now()
                    self._update_metrics(task, success=True)

                    # Log completion
                    self.logger_skill.log_task(
                        task_id=task.id,
                        task_type=task.type,
                        source=task.source,
                        status="completed",
                        agent=task.agent_used,
                        skill=task.skill_used,
                    )

                    self.logger.info(f"Task completed: {task.id} -> Done/")
                    return True
            else:
                fail_path = self.pending_approval / task.action_file.name
                if safe_move_file(task.action_file, fail_path):
                    task.action_file = fail_path
                    task.state = TaskState.FAILED
                    task.error_message = "Processing failed"
                    task.updated_at = datetime.now()
                    self._update_metrics(task, success=False)

                    # Log failure
                    self.logger_skill.log_task(
                        task_id=task.id,
                        task_type=task.type,
                        source=task.source,
                        status="failed",
                    )

                    self.logger.warning(f"Task failed: {task.id} -> Pending_Approval/")
                    return False

        except Exception as e:
            self.logger.error(f"Task processing error: {e}")
            task.state = TaskState.FAILED
            task.error_message = str(e)
            return False

        return False

    def _update_metrics(self, task: Task, success: bool) -> None:
        """Update metrics."""
        self.metrics["total_processed"] += 1
        if success:
            self.metrics["completed"] += 1
        else:
            self.metrics["failed"] += 1

        source = task.source.lower()
        if source in self.metrics["channels"]:
            self.metrics["channels"][source] += 1

        if task.agent_used:
            self.metrics["agents"][task.agent_used] = (
                self.metrics["agents"].get(task.agent_used, 0) + 1
            )

        if task.skill_used:
            self.metrics["skills"][task.skill_used] = (
                self.metrics["skills"].get(task.skill_used, 0) + 1
            )

    def update_dashboard(self) -> None:
        """Update the vault dashboard."""
        dashboard = self.vault_path / "Dashboard.md"

        inbox_count = len(list(self.inbox.glob("*"))) if self.inbox.exists() else 0
        needs_action_count = len(list(self.needs_action.glob("*.md"))) if self.needs_action.exists() else 0
        in_progress_count = len(list(self.in_progress.glob("*.md"))) if self.in_progress.exists() else 0
        done_count = len(list(self.done.glob("*.md"))) if self.done.exists() else 0
        pending_count = len(list(self.pending_approval.glob("*.md"))) if self.pending_approval.exists() else 0

        now = datetime.now()

        # Channel stats
        ch = self.metrics["channels"]
        channel_rows = "\n".join(
            f"| {name.capitalize():12} | {count:5} |"
            for name, count in ch.items()
        )

        # Agent stats
        agent_rows = "\n".join(
            f"| {name:25} | {count:5} |"
            for name, count in self.metrics["agents"].items()
        ) or "| (no agent activity yet)   |       |"

        # Skill stats
        skill_rows = "\n".join(
            f"| {name:30} | {count:5} |"
            for name, count in self.metrics["skills"].items()
        ) or "| (no skill activity yet)        |       |"

        # Watcher status
        watcher_status = "\n".join(
            f"| {name.capitalize():12} | {'Active' if w else 'Inactive':8} |"
            for name, w in self.watchers.items()
        ) or "| (no watchers configured)       |         |"

        content = f"""---
last_updated: {now.isoformat()}
version: "2.1.0"
status: active
employee_name: "AI Employee Silver"
tier: silver
---

# AI Employee Dashboard (SILVER TIER)

> **System Status**: {"Operational" if self.is_running or True else "Stopped"} (Silver Tier)
> **Last Check**: {now.strftime("%Y-%m-%d %H:%M:%S")}
> **Mode**: {"Dry Run (Safe)" if self.dry_run else "Live Execution"}

---

## Quick Stats

| Metric             | Count | Status |
|--------------------|-------|--------|
| Inbox Items        | {inbox_count:5} | {"needs attention" if inbox_count > 0 else "clear"} |
| Pending Actions    | {needs_action_count:5} | {"backlog" if needs_action_count > 5 else "ok"} |
| In Progress        | {in_progress_count:5} | {"active" if in_progress_count > 0 else "idle"} |
| Pending Approval   | {pending_count:5} | {"review needed" if pending_count > 0 else "clear"} |
| Completed          | {done_count:5} | archive |

---

## Lifetime Metrics

| Metric           | Count |
|------------------|-------|
| Total Processed  | {self.metrics['total_processed']:5} |
| Completed        | {self.metrics['completed']:5} |
| Failed           | {self.metrics['failed']:5} |
| Pending          | {needs_action_count:5} |

---

## Channel Activity

| Channel      | Tasks |
|--------------|-------|
{channel_rows}

---

## Watcher Status

| Watcher      | Status   |
|--------------|----------|
{watcher_status}

---

## Agent Usage

| Agent                     | Tasks |
|---------------------------|-------|
{agent_rows}

---

## Skill Usage

| Skill                          | Tasks |
|--------------------------------|-------|
{skill_rows}

---

## System Info

**Last Run**: {now.strftime("%Y-%m-%d %H:%M:%S")}
**Tier**: Silver
**Dry Run**: {self.dry_run}
**Watchers Enabled**: {len(self.watchers)}

---

*Generated by AI Employee v2.1 (Silver Tier)*
"""
        dashboard.write_text(content, encoding="utf-8")
        self.logger.debug("Dashboard updated")

    def process_cycle(self) -> int:
        """Run one processing cycle."""
        processed = 0
        work_items = self.scan_for_work()

        if work_items:
            self.logger.info(f"Found {len(work_items)} work item(s)")

            for item in work_items:
                task = self.claim_task(item)
                if not task:
                    continue

                if self.process_task(task):
                    processed += 1

                self.processed_today.add(item.name)

        self.update_dashboard()
        self._save_metrics()
        return processed

    def run(self, interval: int = 60) -> None:
        """Run the orchestrator main loop."""
        self.is_running = True

        self.logger.info("=" * 60)
        self.logger.info("AI Employee Orchestrator Starting (Silver Tier)")
        self.logger.info("=" * 60)
        self.logger.info(f"Vault: {self.vault_path}")
        self.logger.info(f"Mode: {'Dry Run' if self.dry_run else 'Live'}")
        self.logger.info(f"Check interval: {interval}s")
        self.logger.info(f"Watchers enabled: {list(self.watchers.keys())}")
        self.logger.info("Press Ctrl+C to stop")
        self.logger.info("=" * 60)

        self.update_dashboard()

        try:
            while self.is_running:
                cycle_start = time.time()
                try:
                    processed = self.process_cycle()
                    if processed > 0:
                        self.logger.info(f"Cycle complete: {processed} item(s) processed")
                except Exception as e:
                    self.logger.error(f"Error in processing cycle: {e}", exc_info=True)

                elapsed = time.time() - cycle_start
                sleep_time = max(0, interval - elapsed)
                if sleep_time > 0 and self.is_running:
                    time.sleep(sleep_time)

        except KeyboardInterrupt:
            self.logger.info("Interrupted by user")
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        """Clean shutdown."""
        self.is_running = False
        self.logger.info("Orchestrator shutting down")

        # Close watchers
        for name, watcher in self.watchers.items():
            try:
                watcher.stop()
                self.logger.info(f"Stopped {name} watcher")
            except Exception as e:
                self.logger.error(f"Error stopping {name} watcher: {e}")

        # Close skills
        try:
            self.linkedin_skill.close()
            self.whatsapp_skill.close()
        except Exception:
            pass

        try:
            self.update_dashboard()
            self._save_metrics()
        except Exception as e:
            self.logger.error(f"Final update failed: {e}")

        self.logger.info("Shutdown complete")

    def run_once(self) -> int:
        """Run single processing cycle."""
        self.logger.info("Running single processing cycle")
        return self.process_cycle()


def main():
    import argparse
    from dotenv import load_dotenv

    load_dotenv()

    parser = argparse.ArgumentParser(
        description="AI Employee Orchestrator (Silver Tier)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python orchestrator.py --vault ./AI_Employee_Vault
  python orchestrator.py --live --vault ./AI_Employee_Vault
  python orchestrator.py --once --vault ./AI_Employee_Vault
  python orchestrator.py --no-watchers --vault ./AI_Employee_Vault
        """,
    )

    parser.add_argument("--vault", type=str, default=os.getenv("VAULT_PATH", "./AI_Employee_Vault"))
    parser.add_argument("--interval", type=int, default=int(os.getenv("CHECK_INTERVAL", "60")))
    parser.add_argument("--once", action="store_true", help="Run one cycle and exit")
    parser.add_argument("--live", action="store_true", help="Live mode (executes Claude CLI)")
    parser.add_argument("--no-watchers", action="store_true", help="Disable watchers")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()
    if not vault_path.exists():
        print(f"Error: Vault path does not exist: {vault_path}")
        return 1

    dry_run = not args.live
    if os.getenv("DRY_RUN", "true").lower() == "false":
        dry_run = False

    claude_cmd = os.getenv("CLAUDE_CODE_PATH", "claude")

    print(f"AI Employee Orchestrator (Silver Tier)")
    print(f"  Vault: {vault_path}")
    print(f"  Mode: {'Dry Run' if dry_run else 'LIVE'}")
    print(f"  Interval: {args.interval}s")
    print(f"  Watchers: {'Enabled' if not args.no_watchers else 'Disabled'}")
    if args.once:
        print(f"  Mode: Single run")
    print()

    orchestrator = AIEmployeeOrchestrator(
        vault_path=str(vault_path),
        claude_code_path=claude_cmd,
        dry_run=dry_run,
        enable_watchers=not args.no_watchers,
    )

    if args.verbose:
        orchestrator.logger.setLevel(logging.DEBUG)

    try:
        if args.once:
            count = orchestrator.run_once()
            print(f"\nProcessed {count} item(s)")
        else:
            orchestrator.run(interval=args.interval)
    except KeyboardInterrupt:
        print("\nGoodbye!")

    return 0


if __name__ == "__main__":
    exit(main())
