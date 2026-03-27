#!/usr/bin/env python3
"""
Silver Tier AI Employee - Complete Demo

Demonstrates the full Silver Tier upgrade:
1. Setup check
2. Multi-channel watcher system (Gmail, WhatsApp, LinkedIn)
3. Dynamic skill loading
4. Agent framework and routing
5. Claude CLI execution (dry-run)
6. Enhanced dashboard with metrics

Usage:
    python demo_silver.py
"""

import os
import sys
import time
import json
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))


class C:
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    MAGENTA = "\033[95m"
    BOLD = "\033[1m"
    END = "\033[0m"


def banner(text):
    print(f"\n{C.BOLD}{C.CYAN}{'=' * 70}{C.END}")
    print(f"{C.BOLD}{C.CYAN}{text.center(70)}{C.END}")
    print(f"{C.BOLD}{C.CYAN}{'=' * 70}{C.END}\n")


def step(n, text):
    print(f"\n{C.BOLD}{C.YELLOW}STEP {n}: {text}{C.END}")
    print(f"{C.YELLOW}{'─' * 70}{C.END}\n")


def ok(text):
    print(f"  {C.GREEN}[OK]{C.END} {text}")


def info(text):
    print(f"  {C.BLUE}[..]{C.END} {text}")


def pause(s=1.5):
    time.sleep(s)


def show_file(path, max_lines=25):
    if not path.exists():
        print(f"  {C.RED}File not found: {path}{C.END}")
        return
    lines = path.read_text(encoding="utf-8").splitlines()[:max_lines]
    print(f"{C.CYAN}  ┌{'─' * 66}┐{C.END}")
    print(f"{C.CYAN}  │{C.BOLD} {path.name[:64]:64} {C.CYAN}│{C.END}")
    print(f"{C.CYAN}  ├{'─' * 66}┤{C.END}")
    for line in lines:
        display = line[:64] if len(line) <= 64 else line[:61] + "..."
        print(f"{C.CYAN}  │{C.END} {display:64} {C.CYAN}│{C.END}")
    if len(path.read_text().splitlines()) > max_lines:
        print(f"{C.CYAN}  │{C.END} {'... (truncated)':64} {C.CYAN}│{C.END}")
    print(f"{C.CYAN}  └{'─' * 66}┘{C.END}")


def count_files(folder):
    if not folder.exists():
        return 0
    return len([f for f in folder.iterdir() if f.is_file() and not f.name.startswith(".")])


def main():
    vault_path = Path("./AI_Employee_Vault").resolve()

    if not vault_path.exists():
        print(f"{C.RED}Vault not found at {vault_path}{C.END}")
        print("Run: python setup_check.py --fix --vault ./AI_Employee_Vault")
        return 1

    banner("AI EMPLOYEE - SILVER TIER DEMO")
    print(f"  Vault: {vault_path}")
    print(f"  Time:  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    pause(1)

    # ══════════════════════════════════════════════════════════════
    # STEP 1: SETUP CHECK
    # ══════════════════════════════════════════════════════════════
    step(1, "SETUP VALIDATION")

    from setup_check import check_python_version, check_packages, check_vault_structure
    check_python_version()
    check_packages(auto_fix=False)
    check_vault_structure(vault_path, auto_fix=True)
    pause(1)

    # ══════════════════════════════════════════════════════════════
    # STEP 2: SKILL SYSTEM
    # ══════════════════════════════════════════════════════════════
    step(2, "DYNAMIC SKILL LOADING")

    from skill_loader import SkillLoader
    loader = SkillLoader(str(vault_path))

    print(f"  {C.BOLD}Loaded {len(loader.skills)} skills:{C.END}")
    for name in loader.list_skills():
        skill = loader.get_skill(name)
        print(f"    {C.CYAN}- {name}{C.END} (v{skill.version})")

    # Show a sample skill
    sample = loader.get_skill("Email_Reply_Skill")
    if sample:
        print(f"\n  {C.BOLD}Sample skill prompt fragment:{C.END}")
        prompt = loader.get_skill_prompt(sample)
        for line in prompt.splitlines()[:8]:
            print(f"    {C.CYAN}{line}{C.END}")
        print(f"    {C.CYAN}...{C.END}")

    ok("Skill system operational")
    pause(1)

    # ══════════════════════════════════════════════════════════════
    # STEP 3: AGENT FRAMEWORK
    # ══════════════════════════════════════════════════════════════
    step(3, "AGENT FRAMEWORK")

    from agent_router import AgentRouter
    router = AgentRouter(str(vault_path))

    print(f"  {C.BOLD}Loaded {len(router.agents)} agents:{C.END}")
    for name, agent in router.agents.items():
        skills_str = ", ".join(agent.allowed_skills)
        print(f"    {C.CYAN}- {name}{C.END}")
        print(f"      Skills: {skills_str}")

    ok("Agent framework operational")
    pause(1)

    # ══════════════════════════════════════════════════════════════
    # STEP 4: MULTI-CHANNEL SIMULATION
    # ══════════════════════════════════════════════════════════════
    step(4, "MULTI-CHANNEL TASK INGESTION")

    # Simulate Gmail task
    gmail_task = vault_path / "Needs_Action" / "GMAIL_20260221_120000_client_proposal.md"
    gmail_task.write_text("""---
Source: gmail
From: john@acmecorp.com
Subject: Q1 Proposal Review Request
Timestamp: 2026-02-21T12:00:00
Detected_Skill: Email_Reply_Skill
Priority: high
---

Hi,

Please review the attached Q1 proposal and send your feedback by Friday.
The board meeting is Monday so we need to finalize numbers.

Best regards,
John
""", encoding="utf-8")
    ok(f"Simulated Gmail task: {gmail_task.name}")

    # Simulate WhatsApp task
    wa_task = vault_path / "Needs_Action" / "WHATSAPP_20260221_120100_Sarah.md"
    wa_task.write_text("""---
Source: whatsapp
From: Sarah (+1-555-0123)
Subject: WhatsApp from Sarah (3 msgs)
Timestamp: 2026-02-21T12:01:00
Detected_Skill: Client_Communication_Skill
Priority: medium
Message_Count: 3
---

[12:00] Sarah: Hey, are we still on for the meeting tomorrow?
[12:01] Sarah: I need to prep the slides beforehand
[12:02] Sarah: Let me know ASAP
""", encoding="utf-8")
    ok(f"Simulated WhatsApp task: {wa_task.name}")

    # Simulate LinkedIn task
    li_task = vault_path / "Needs_Action" / "LINKEDIN_20260221_120200_recruiter.md"
    li_task.write_text("""---
Source: linkedin
From: Alex Thompson (Tech Recruiter @ BigCorp)
Subject: Exciting Senior Role Opportunity
Timestamp: 2026-02-21T12:02:00
Detected_Skill: Social_Media_Response_Skill
Priority: medium
Type: message
---

Hi there,

I came across your profile and was impressed by your experience.
We have an exciting Senior Engineer role that I think would be a great fit.
Would you be open to a quick chat this week?

Best,
Alex
""", encoding="utf-8")
    ok(f"Simulated LinkedIn task: {li_task.name}")

    pause(1)

    # ══════════════════════════════════════════════════════════════
    # STEP 5: ROUTING & EXECUTION
    # ══════════════════════════════════════════════════════════════
    step(5, "SKILL-BASED ROUTING + CLAUDE EXECUTION (DRY RUN)")

    from orchestrator import AIEmployeeOrchestrator

    orch = AIEmployeeOrchestrator(
        vault_path=str(vault_path),
        dry_run=True,
    )

    work_items = orch.scan_for_work()
    print(f"  {C.BOLD}Found {len(work_items)} task(s) in queue{C.END}\n")

    for item in work_items:
        # Only process our demo tasks
        if not any(item.name.startswith(p) for p in ("GMAIL_", "WHATSAPP_", "LINKEDIN_")):
            continue

        task = orch.claim_task(item)
        if not task:
            continue

        info(f"Claimed: {task.action_file.name}")
        info(f"  Source: {task.source} | Skill: {task.detected_skill} | Priority: {task.priority}")

        # Route through agent
        result = orch.router.route_and_execute(task.action_file, dry_run=True)
        ok(f"Routed to {result.agent_name} via {result.skill_name}")

        # Move to Done (using safe_move_file for Windows compatibility)
        done_path = orch.done / task.action_file.name
        if task.action_file.exists():
            from file_utils import safe_move_file
            safe_move_file(task.action_file, done_path)

        # Update metrics
        orch.metrics["total_processed"] += 1
        orch.metrics["completed"] += 1
        source = task.source.lower()
        if source in orch.metrics["channels"]:
            orch.metrics["channels"][source] += 1
        orch.metrics["agents"][result.agent_name] = orch.metrics["agents"].get(result.agent_name, 0) + 1
        orch.metrics["skills"][result.skill_name] = orch.metrics["skills"].get(result.skill_name, 0) + 1

        print()

    pause(1)

    # ══════════════════════════════════════════════════════════════
    # STEP 6: DASHBOARD
    # ══════════════════════════════════════════════════════════════
    step(6, "ENHANCED DASHBOARD")

    orch.update_dashboard()
    ok("Dashboard.md updated with Silver Tier metrics")
    print()
    show_file(vault_path / "Dashboard.md", max_lines=45)
    pause(1)

    # ══════════════════════════════════════════════════════════════
    # STEP 7: SHOW PROCESSED FILES
    # ══════════════════════════════════════════════════════════════
    step(7, "PROCESSED TASKS IN /Done")

    done_dir = vault_path / "Done"
    for f in sorted(done_dir.glob("*.md"))[-3:]:
        if any(f.name.startswith(p) for p in ("GMAIL_", "WHATSAPP_", "LINKEDIN_")):
            print(f"  {C.CYAN}{f.name}{C.END}")
            show_file(f, max_lines=15)
            print()

    pause(1)

    # ══════════════════════════════════════════════════════════════
    # STEP 8: ARCHITECTURE OVERVIEW
    # ══════════════════════════════════════════════════════════════
    step(8, "SILVER TIER ARCHITECTURE")

    print(f"""{C.CYAN}
  ┌─────────────────────────────────────────────────────────────────┐
  │              AI EMPLOYEE - SILVER TIER ARCHITECTURE             │
  └─────────────────────────────────────────────────────────────────┘

  PERCEPTION LAYER (Watchers)
  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
  │  Gmail   │ │ WhatsApp │ │ LinkedIn │ │  Files   │
  │ Watcher  │ │ Watcher  │ │ Watcher  │ │ Watcher  │
  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘
       │             │             │             │
       └──────┬──────┴──────┬──────┘             │
              │             │                    │
              ▼             ▼                    ▼
       ┌─────────────────────────────────────────┐
       │           Needs_Action/                  │
       │      (Unified Task Format)               │
       └──────────────┬──────────────────────────┘
                      │
                      ▼
       ┌──────────────────────────────────────────┐
       │           ORCHESTRATOR                    │
       │    ┌──────────────────────────┐           │
       │    │     Skill Loader         │           │
       │    │  (6 skills from .md)     │           │
       │    └───────────┬──────────────┘           │
       │                │                          │
       │    ┌───────────▼──────────────┐           │
       │    │     Agent Router         │           │
       │    │  Communication_Agent     │           │
       │    │  Analysis_Agent          │           │
       │    │  Operations_Agent        │           │
       │    └───────────┬──────────────┘           │
       └────────────────┼──────────────────────────┘
                        │
                        ▼
       ┌──────────────────────────────────────────┐
       │         Claude CLI Execution              │
       │    (with retry + timeout + dry-run)        │
       └──────────────────────────────────────────┘
                        │
              ┌─────────┼─────────┐
              ▼         ▼         ▼
         ┌────────┐ ┌────────┐ ┌────────┐
         │ Done/  │ │Pending │ │ Logs/  │
         │        │ │Approval│ │        │
         └────────┘ └────────┘ └────────┘{C.END}
""")
    pause(1)

    # ══════════════════════════════════════════════════════════════
    # SUMMARY
    # ══════════════════════════════════════════════════════════════
    banner("SILVER TIER DEMO COMPLETE")

    print(f"""
  {C.BOLD}Silver Tier Deliverables:{C.END}

  {C.GREEN}[done]{C.END} gmail_watcher.py      - Gmail IMAP polling + task creation
  {C.GREEN}[done]{C.END} whatsapp_watcher.py   - File-drop + webhook ingestion
  {C.GREEN}[done]{C.END} linkedin_watcher.py   - File-drop + API polling
  {C.GREEN}[done]{C.END} skill_loader.py       - Dynamic skill system (6 core skills)
  {C.GREEN}[done]{C.END} agent_router.py       - 3 agents + Claude CLI execution
  {C.GREEN}[done]{C.END} setup_check.py        - Dependency & env validation
  {C.GREEN}[done]{C.END} orchestrator.py       - Silver Tier orchestration
  {C.GREEN}[done]{C.END} Dashboard.md          - Channel/agent/skill metrics
  {C.GREEN}[done]{C.END} .env.template         - Secure configuration

  {C.BOLD}Quick Start:{C.END}

  1. python setup_check.py --fix
  2. cp .env.template .env && edit .env
  3. python orchestrator.py --vault ./AI_Employee_Vault
  4. Drop files into AI_Employee_Vault/Inbox/
  5. Watch Dashboard.md update
""")

    # Cleanup demo files
    for folder in ["Done", "In_Progress", "Needs_Action"]:
        path = vault_path / folder
        for f in path.glob("*.md"):
            if any(f.name.startswith(p) for p in ("GMAIL_2026021", "WHATSAPP_2026021", "LINKEDIN_2026021")):
                f.unlink()

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print(f"\n{C.YELLOW}Demo interrupted{C.END}")
        sys.exit(0)
    except Exception as e:
        print(f"\n{C.RED}Demo error: {e}{C.END}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
