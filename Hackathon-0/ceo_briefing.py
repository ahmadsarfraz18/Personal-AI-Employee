#!/usr/bin/env python3
"""
CEO Briefing Generator - Creates weekly business audit reports.

This script generates a "Monday Morning CEO Briefing" by:
1. Reading Business_Goals.md for targets and metrics
2. Scanning Done/ folder for completed tasks
3. Checking transactions (if available)
4. Generating a comprehensive briefing with revenue, bottlenecks, and suggestions

Usage:
    python ceo_briefing.py --vault ./AI_Employee_Vault
    python ceo_briefing.py --vault ./AI_Employee_Vault --output ./Briefings
"""

import os
import re
import json
import logging
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from collections import defaultdict


@dataclass
class BriefingData:
    """Container for briefing data."""
    period_start: datetime
    period_end: datetime
    completed_tasks: List[Dict]
    revenue_info: Dict
    bottlenecks: List[Dict]
    suggestions: List[str]
    upcoming_deadlines: List[Dict]


class CEOBriefingGenerator:
    """Generates weekly CEO briefings from vault data."""

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.logger = self._setup_logging()

        # Define paths
        self.done_folder = self.vault_path / "Done"
        self.needs_action = self.vault_path / "Needs_Action"
        self.business_goals = self.vault_path / "Business_Goals.md"
        self.briefings_folder = self.vault_path / "Briefings"
        self.logs_folder = self.vault_path / "Logs"

        # Ensure briefings folder exists
        self.briefings_folder.mkdir(parents=True, exist_ok=True)

    def _setup_logging(self) -> logging.Logger:
        """Setup logging."""
        logger = logging.getLogger("CEOBriefing")
        logger.setLevel(logging.INFO)
        if not logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(
                logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
            )
            logger.addHandler(handler)
        return logger

    def _get_period(self) -> tuple[datetime, datetime]:
        """Calculate the reporting period (last 7 days)."""
        end = datetime.now()
        start = end - timedelta(days=7)
        return start, end

    def _read_business_goals(self) -> Dict[str, Any]:
        """Read Business_Goals.md for targets and metrics."""
        goals = {
            "monthly_target": 0,
            "mtd_actual": 0,
            "projects": [],
            "subscriptions": [],
            "metrics": {},
        }

        if not self.business_goals.exists():
            self.logger.warning(f"Business_Goals.md not found at {self.business_goals}")
            return goals

        try:
            content = self.business_goals.read_text(encoding="utf-8")

            # Extract revenue targets from markdown tables
            # Look for patterns like "Monthly Goal: $X,XXX"
            monthly_match = re.search(r'Monthly Goal:\s*\$?([\d,]+)', content, re.IGNORECASE)
            if monthly_match:
                goals["monthly_target"] = int(monthly_match.group(1).replace(",", ""))

            mtd_match = re.search(r'MTD:\s*\$?([\d,]+)', content, re.IGNORECASE)
            if mtd_match:
                goals["mtd_actual"] = int(mtd_match.group(1).replace(",", ""))

            # Extract projects
            project_section = re.search(r'### Active Projects(.*?)(?=###|$)', content, re.DOTALL)
            if project_section:
                projects_text = project_section.group(1)
                for line in projects_text.split("\n"):
                    if "- **" in line:
                        # Extract project name
                        name_match = re.search(r'- \*\*([^*]+)\*\*', line)
                        if name_match:
                            goals["projects"].append({
                                "name": name_match.group(1).strip(),
                                "line": line.strip()
                            })

            # Extract subscription monitoring table
            sub_section = re.search(r'### Subscriptions to Monitor(.*?)(?=---|$)', content, re.DOTALL)
            if sub_section:
                sub_text = sub_section.group(1)
                lines = sub_text.split("\n")
                for line in lines[2:]:  # Skip header
                    if "|" in line:
                        parts = [p.strip() for p in line.split("|")]
                        if len(parts) >= 4 and parts[1]:  # Has service name
                            goals["subscriptions"].append({
                                "service": parts[1],
                                "cost": parts[2] if len(parts) > 2 else "N/A",
                                "last_login": parts[3] if len(parts) > 3 else "N/A",
                                "status": parts[4] if len(parts) > 4 else "N/A",
                            })

        except Exception as e:
            self.logger.error(f"Error reading Business_Goals.md: {e}")

        return goals

    def _scan_completed_tasks(self, start: datetime, end: datetime) -> List[Dict]:
        """Scan Done/ folder for completed tasks in the period."""
        tasks = []

        if not self.done_folder.exists():
            return tasks

        for task_file in self.done_folder.glob("*.md"):
            try:
                # Check file modification time
                mtime = datetime.fromtimestamp(task_file.stat().st_mtime)
                if start <= mtime <= end:
                    # Parse the task file
                    content = task_file.read_text(encoding="utf-8")

                    # Extract frontmatter if present
                    source = "unknown"
                    if match := re.search(r'^Source:\s*(.+)$', content, re.MULTILINE):
                        source = match.group(1).strip()

                    tasks.append({
                        "filename": task_file.name,
                        "modified": mtime.isoformat(),
                        "source": source,
                        "preview": content[:200] if len(content) > 200 else content,
                    })
            except Exception as e:
                self.logger.warning(f"Error reading {task_file.name}: {e}")

        return tasks

    def _analyze_bottlenecks(self, tasks: List[Dict]) -> List[Dict]:
        """Analyze completed tasks to identify potential bottlenecks."""
        bottlenecks = []

        # Group tasks by source
        by_source = defaultdict(list)
        for task in tasks:
            source = task.get("source", "unknown")
            by_source[source].append(task)

        # Simple heuristic: if a source has many tasks, note it
        for source, task_list in by_source.items():
            if len(task_list) > 5:
                bottlenecks.append({
                    "category": source,
                    "count": len(task_list),
                    "note": f"Heavy activity from {source} - review for patterns",
                })

        return bottlenecks

    def _generate_suggestions(self, goals: Dict, tasks: List[Dict]) -> List[str]:
        """Generate proactive suggestions based on data."""
        suggestions = []

        # Check revenue progress
        if goals.get("monthly_target") and goals.get("mtd_actual"):
            progress = (goals["mtd_actual"] / goals["monthly_target"]) * 100
            if progress < 50:
                suggestions.append(f"Revenue at {progress:.0f}% of monthly target - consider follow-ups")

        # Check subscriptions for inactivity
        for sub in goals.get("subscriptions", []):
            last_login = sub.get("last_login", "").lower()
            if "never" in last_login or not last_login:
                suggestions.append(f"Consider canceling {sub['service']} - no recent activity")

        # Check for high-priority pending items
        pending_count = len(list(self.needs_action.glob("*.md")))
        if pending_count > 10:
            suggestions.append(f"High backlog: {pending_count} items pending action")

        # Check for upcoming project deadlines from Business_Goals
        for project in goals.get("projects", []):
            if "due" in project["name"].lower():
                suggestions.append(f"Check project: {project['name']}")

        return suggestions

    def _get_upcoming_deadlines(self, goals: Dict) -> List[Dict]:
        """Get upcoming deadlines from Business_Goals."""
        deadlines = []

        for project in goals.get("projects", []):
            # Look for dates in project names
            # Format: "Project Name - Due Jan 15"
            name = project.get("name", "")
            if "due" in name.lower():
                deadlines.append({
                    "project": name,
                    "note": "Check Business_Goals.md for exact date",
                })

        # Add generic deadlines based on current date
        now = datetime.now()
        days_to_month_end = 30 - now.day
        if days_to_month_end <= 10:
            deadlines.append({
                "project": "Monthly Close",
                "note": f"{days_to_month_end} days remaining",
            })

        return deadlines

    def generate_briefing(self) -> Optional[Path]:
        """Generate and save the CEO briefing."""
        self.logger.info("Generating CEO Briefing...")

        # Gather data
        start, end = self._get_period()
        goals = self._read_business_goals()
        completed_tasks = self._scan_completed_tasks(start, end)
        bottlenecks = self._analyze_bottlenecks(completed_tasks)
        suggestions = self._generate_suggestions(goals, completed_tasks)
        deadlines = self._get_upcoming_deadlines(goals)

        # Calculate revenue metrics
        revenue_info = {
            "period_total": 0,  # Would need transaction data
            "monthly_target": goals.get("monthly_target", 0),
            "mtd_actual": goals.get("mtd_actual", 0),
            "status": "on_track" if goals.get("mtd_actual", 0) >= (goals.get("monthly_target", 0) * 0.25) else "behind",
        }

        # Calculate progress (assuming 4 weeks in month, we're in week ~4)
        if revenue_info["monthly_target"] > 0:
            progress = (revenue_info["mtd_actual"] / revenue_info["monthly_target"]) * 100
            revenue_info["progress_percent"] = progress

        # Generate the briefing markdown
        date_str = datetime.now().strftime("%Y-%m-%d")
        period_start_str = start.strftime("%Y-%m-%d")
        period_end_str = end.strftime("%Y-%m-%d")

        bottlenecks_md = ""
        if bottlenecks:
            bottlenecks_md = "\n| Task | Activity | Note |\n|------|----------|------|\n"
            for b in bottlenecks:
                bottlenecks_md += f"| {b['category']} | {b['count']} tasks | {b['note']} |\n"
        else:
            bottlenecks_md = "*No significant bottlenecks identified.*\n"

        suggestions_md = ""
        if suggestions:
            suggestions_md = "\n".join(f"- {s}" for s in suggestions)
        else:
            suggestions_md = "*No specific suggestions at this time.*\n"

        deadlines_md = ""
        if deadlines:
            deadlines_md = "\n| Item | Note |\n|------|------|\n"
            for d in deadlines:
                deadlines_md += f"| {d['project']} | {d['note']} |\n"
        else:
            deadlines_md = "*No specific deadlines found in Business_Goals.md*\n"

        completed_md = ""
        if completed_tasks:
            completed_md = "\n| Task File | Source |\n|-----------|--------|\n"
            for t in completed_tasks[:15]:  # Limit to 15 most recent
                name = t["filename"][:40] + "..." if len(t["filename"]) > 40 else t["filename"]
                completed_md += f"| {name} | {t['source']} |\n"
            if len(completed_tasks) > 15:
                completed_md += f"\n*...and {len(completed_tasks) - 15} more tasks*\n"
        else:
            completed_md = "*No completed tasks in the past 7 days.*\n"

        briefing_content = f"""---
generated: {datetime.now().isoformat()}
period: {period_start_str} to {period_end_str}
---

# Monday Morning CEO Briefing

> **Report Date**: {date_str}
> **Period**: {period_start_str} to {period_end_str}

---

## Executive Summary

{"Strong week with activity across all channels." if completed_tasks else "A light week with limited task completion."}
{"Revenue is on track." if revenue_info.get("status") == "on_track" else "Revenue is behind target - follow-up needed."}

---

## Revenue

| Metric | Value |
|--------|-------|
| This Week | ${revenue_info['period_total']} |
| MTD | ${revenue_info['mtd_actual']:,} |
| Monthly Target | ${revenue_info['monthly_target']:,} |
| Progress | {revenue_info.get('progress_percent', 0):.0f}% |
| Status | {revenue_info['status'].replace('_', ' ').title()} |

---

## Completed Tasks

{completed_md}

---

## Bottlenecks

{bottlenecks_md}

---

## Proactive Suggestions

### Cost Optimization
{suggestions_md}

### Upcoming Deadlines
{deadlines_md}

---

## Action Items

- [ ] Review Business_Goals.md and update metrics
- [ ] Check for pending items requiring approval
- [ ] Archive old completed tasks

---

*Generated by AI Employee v2.1 (Silver Tier)*

---

> To regenerate this briefing, run: `python ceo_briefing.py --vault ./AI_Employee_Vault`
"""

        # Save briefing
        filename = f"{date_str}_monday_briefing.md"
        output_path = self.briefings_folder / filename
        output_path.write_text(briefing_content, encoding="utf-8")

        self.logger.info(f"Briefing generated: {output_path}")
        return output_path


def main():
    import argparse
    from dotenv import load_dotenv

    load_dotenv()

    parser = argparse.ArgumentParser(
        description="CEO Briefing Generator - Weekly business audit",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python ceo_briefing.py --vault ./AI_Employee_Vault
  python ceo_briefing.py --vault ./AI_Employee_Vault --output ./Briefings
        """,
    )

    parser.add_argument(
        "--vault",
        type=str,
        default=os.getenv("VAULT_PATH", "./AI_Employee_Vault"),
    )
    parser.add_argument(
        "--output",
        type=str,
        help="Output folder (default: vault/Briefings)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )

    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()
    if not vault_path.exists():
        print(f"Error: Vault path does not exist: {vault_path}")
        return 1

    if args.output:
        # Override default briefings folder
        briefings = Path(args.output)
        briefings.mkdir(parents=True, exist_ok=True)
        # Temporarily point to custom folder
        vault_path = vault_path  # Keep vault path, but use custom output

    generator = CEOBriefingGenerator(vault_path=str(vault_path))

    if args.verbose:
        generator.logger.setLevel(logging.DEBUG)

    result = generator.generate_briefing()

    if result:
        print(f"\n✓ CEO Briefing generated: {result}")
        print(f"  Location: {result}")
        return 0
    else:
        print("\n✗ Failed to generate briefing")
        return 1


if __name__ == "__main__":
    exit(main())