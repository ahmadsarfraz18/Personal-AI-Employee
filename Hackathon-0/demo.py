#!/usr/bin/env python3
"""
Bronze Tier AI Employee - Complete Live Demo

This script demonstrates the full Bronze Tier workflow:
1. Show vault structure
2. Start FileSystemWatcher
3. Start Orchestrator
4. Drop test files
5. Watch the magic happen

Usage:
    python demo.py
"""

import os
import sys
import time
import threading
from pathlib import Path
from datetime import datetime

# Colors for terminal output
class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    MAGENTA = '\033[95m'
    BOLD = '\033[1m'
    END = '\033[0m'

def clear():
    """Clear terminal."""
    os.system('clear' if os.name != 'nt' else 'cls')

def print_banner(text):
    """Print a banner."""
    print(f"\n{Colors.BOLD}{Colors.CYAN}{'=' * 70}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{text.center(70)}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{'=' * 70}{Colors.END}\n")

def print_step(step_num, text):
    """Print a step."""
    print(f"\n{Colors.BOLD}{Colors.YELLOW}STEP {step_num}: {text}{Colors.END}")
    print(f"{Colors.YELLOW}{'-' * 70}{Colors.END}\n")

def print_success(text):
    """Print success."""
    print(f"{Colors.GREEN}✅ {text}{Colors.END}")

def print_info(text):
    """Print info."""
    print(f"{Colors.BLUE}ℹ️  {text}{Colors.END}")

def print_cmd(text):
    """Print command."""
    print(f"{Colors.CYAN}   $ {text}{Colors.END}")

def pause(seconds=2):
    """Pause for effect."""
    time.sleep(seconds)

def count_files(folder):
    """Count files in a folder."""
    if not folder.exists():
        return 0
    return len([f for f in folder.iterdir() if f.is_file() and not f.name.startswith('.')])

def show_vault_status(vault_path):
    """Show current vault status."""
    folders = ['Inbox', 'Needs_Action', 'In_Progress', 'Done', 'Pending_Approval', 'Approved']

    print(f"{Colors.BOLD}Current Vault Status:{Colors.END}")
    print(f"{Colors.CYAN}{'─' * 50}{Colors.END}")

    for folder in folders:
        path = vault_path / folder
        count = count_files(path)
        color = Colors.GREEN if count == 0 else Colors.YELLOW if count < 3 else Colors.RED
        print(f"  {color}📁 {folder:20} {count:3} files{Colors.END}")

    # Check Dashboard
    dashboard = vault_path / 'Dashboard.md'
    if dashboard.exists():
        print(f"\n  {Colors.GREEN}📄 Dashboard.md exists{Colors.END}")
    else:
        print(f"\n  {Colors.RED}📄 Dashboard.md missing{Colors.END}")

def show_file_content(file_path, max_lines=30):
    """Show file content."""
    if not file_path.exists():
        print(f"{Colors.RED}File not found: {file_path}{Colors.END}")
        return

    content = file_path.read_text()
    lines = content.split('\n')[:max_lines]

    print(f"{Colors.CYAN}┌{'─' * 68}┐{Colors.END}")
    print(f"{Colors.CYAN}│{Colors.BOLD} {file_path.name[:66]:66} {Colors.CYAN}│{Colors.END}")
    print(f"{Colors.CYAN}├{'─' * 68}┤{Colors.END}")

    for line in lines:
        # Truncate long lines
        if len(line) > 66:
            line = line[:63] + '...'
        print(f"{Colors.CYAN}│{Colors.END} {line:66} {Colors.CYAN}│{Colors.END}")

    if len(content.split('\n')) > max_lines:
        print(f"{Colors.CYAN}│{Colors.END} {'... (truncated)':66} {Colors.CYAN}│{Colors.END}")

    print(f"{Colors.CYAN}└{'─' * 68}┘{Colors.END}")

def main():
    """Run the complete demo."""
    clear()

    vault_path = Path('./ai_employee_vault').resolve()

    print_banner("🤖 AI EMPLOYEE - BRONZE TIER DEMO")
    print(f"\n{Colors.BOLD}Welcome to the Personal AI Employee demonstration!{Colors.END}")
    print(f"This demo shows the complete Bronze Tier workflow.")
    print(f"\n{Colors.YELLOW}Vault Location: {vault_path}{Colors.END}")

    input(f"\n{Colors.GREEN}Press Enter to start the demo...{Colors.END}")

    # ═══════════════════════════════════════════════════════════════
    # STEP 1: Show Vault Structure
    # ═══════════════════════════════════════════════════════════════
    print_step(1, "VAULT STRUCTURE OVERVIEW")

    print(f"{Colors.BOLD}The AI Employee uses Obsidian vault as its memory and GUI:{Colors.END}\n")

    show_vault_status(vault_path)

    print(f"\n{Colors.BOLD}Key Files:{Colors.END}")
    print(f"  📄 Dashboard.md - Real-time system status")
    print(f"  📄 Company_Handbook.md - Rules and procedures")
    print(f"  📁 Skills/ - Agent capability definitions")

    pause(2)

    # ═══════════════════════════════════════════════════════════════
    # STEP 2: Show the Watcher
    # ═══════════════════════════════════════════════════════════════
    print_step(2, "FILE SYSTEM WATCHER")

    print(f"{Colors.BOLD}The Watcher is the AI Employee's sensory system.{Colors.END}")
    print(f"It monitors the /Inbox folder 24/7 for new files.\n")

    print(f"{Colors.YELLOW}In a real deployment, you would run:{Colors.END}")
    print_cmd("python3 filesystem_watcher.py --vault ./ai_employee_vault")

    print(f"\n{Colors.BOLD}Watcher Features:{Colors.END}")
    print(f"  • Real-time file detection using watchdog")
    print(f"  • Duplicate detection (MD5 hash)")
    print(f"  • Automatic metadata extraction")
    print(f"  • YAML frontmatter generation")
    print(f"  • Audit logging to /Logs/")

    pause(2)

    # ═══════════════════════════════════════════════════════════════
    # STEP 3: Show the Orchestrator
    # ═══════════════════════════════════════════════════════════════
    print_step(3, "ORCHESTRATOR")

    print(f"{Colors.BOLD}The Orchestrator coordinates all AI Employee activities.{Colors.END}\n")

    print(f"{Colors.YELLOW}In a real deployment, you would run:{Colors.END}")
    print_cmd("python3 orchestrator.py --vault ./ai_employee_vault")

    print(f"\n{Colors.BOLD}Orchestrator Responsibilities:{Colors.END}")
    print(f"  • Scan /Needs_Action for work items")
    print(f"  • Claim tasks (move to /In_Progress)")
    print(f"  • Generate prompts for Claude Code")
    print(f"  • Update Dashboard.md")
    print(f"  • Handle the HITL workflow")

    print(f"\n{Colors.GREEN}Mode: Dry-run (safe - no real actions executed){Colors.END}")

    pause(2)

    # ═══════════════════════════════════════════════════════════════
    # STEP 4: Drop Test Files
    # ═══════════════════════════════════════════════════════════════
    print_step(4, "DROPPING TEST FILES")

    print(f"{Colors.BOLD}Let's simulate a user dropping files into the Inbox...{Colors.END}\n")

    # Create test files
    test_files = []

    # Test file 1: Invoice
    invoice_file = vault_path / 'Inbox' / 'invoice_2026_01.pdf'
    invoice_file.write_text("Invoice PDF content\nClient: Acme Corp\nAmount: $1,500\nDate: 2026-01-15")
    test_files.append(invoice_file)
    print_success(f"Created: {invoice_file.name} (Simulated PDF)")

    # Test file 2: Data file
    data_file = vault_path / 'Inbox' / 'sales_data.csv'
    data_file.write_text("date,product,amount\n2026-01-01,Widget,450\n2026-01-02,Gadget,320")
    test_files.append(data_file)
    print_success(f"Created: {data_file.name}")

    # Test file 3: Text note
    note_file = vault_path / 'Inbox' / 'meeting_notes.txt'
    note_file.write_text("Meeting with Client A\nDiscussed Q1 roadmap\nAction: Send proposal by Friday")
    test_files.append(note_file)
    print_success(f"Created: {note_file.name}")

    print(f"\n{Colors.BOLD}Files dropped in /Inbox:{Colors.END}")
    for i, f in enumerate(test_files, 1):
        print(f"  {i}. {f.name} ({f.stat().st_size} bytes)")

    show_vault_status(vault_path)

    pause(2)

    # ═══════════════════════════════════════════════════════════════
    # STEP 5: Simulate Watcher Detection
    # ═══════════════════════════════════════════════════════════════
    print_step(5, "WATCHER DETECTION & ACTION FILE CREATION")

    print(f"{Colors.BOLD}The FileSystemWatcher detects the new files...{Colors.END}\n")

    # Import and use the watcher
    sys.path.insert(0, str(Path(__file__).parent))
    from filesystem_watcher import FileSystemWatcher

    watcher = FileSystemWatcher(
        vault_path=str(vault_path),
        check_interval=5,
        use_polling=True
    )

    print(f"{Colors.YELLOW}Watcher scanning /Inbox...{Colors.END}")
    time.sleep(1)

    items = watcher.check_for_updates()

    if items:
        print_success(f"Detected {len(items)} new file(s)!\n")

        for item in items:
            print(f"{Colors.CYAN}  📄 {item.filename}{Colors.END}")
            print(f"     Size: {item.size_bytes} bytes")
            print(f"     Type: {item.mime_type}\n")

            # Create action file
            action_path = watcher.create_action_file(item)
            print_success(f"Created action file: {action_path.name}")

            # Show a sample
            if item.filename == 'meeting_notes.txt':
                print(f"\n{Colors.BOLD}Sample Action File Content:{Colors.END}")
                show_file_content(action_path, 25)

    # Clean up processed files log for demo
    processed_log = vault_path / 'Logs' / 'processed_files.json'
    if processed_log.exists():
        processed_log.unlink()

    pause(2)

    # ═══════════════════════════════════════════════════════════════
    # STEP 6: Orchestrator Processing
    # ═══════════════════════════════════════════════════════════════
    print_step(6, "ORCHESTRATOR PROCESSING")

    print(f"{Colors.BOLD}The Orchestrator scans for work and claims tasks...{Colors.END}\n")

    from orchestrator import AIEmployeeOrchestrator

    orch = AIEmployeeOrchestrator(
        vault_path=str(vault_path),
        dry_run=True
    )

    # Scan for work
    work_items = orch.scan_for_work()
    print(f"{Colors.YELLOW}Scanning /Needs_Action for work items...{Colors.END}")
    time.sleep(1)
    print_success(f"Found {len(work_items)} work item(s)\n")

    # Show work items
    for item in work_items[:3]:
        print(f"  {Colors.CYAN}📋 {item.name}{Colors.END}")

    # Claim first task
    if work_items:
        print(f"\n{Colors.BOLD}Claiming first task...{Colors.END}")
        task = orch.claim_task(work_items[0])

        if task:
            print_success(f"Task claimed: {task.id}")
            print(f"  Moved to: /In_Progress/{task.action_file.name}")
            print(f"  Status: {task.state.value}")

            # Show prompt generation
            print(f"\n{Colors.BOLD}Generated prompt for Claude Code:{Colors.END}")
            print(f"{Colors.CYAN}{'─' * 68}{Colors.END}")
            print(f"  Claude, please process: {task.action_file.name}")
            print(f"  Read the action file and determine next steps.")
            print(f"  Create a Plan.md if multi-step work is needed.")
            print(f"  Update Dashboard.md when complete.")
            print(f"  Move file to /Done when finished.")
            print(f"{Colors.CYAN}{'─' * 68}{Colors.END}")

    pause(2)

    # ═══════════════════════════════════════════════════════════════
    # STEP 7: Dashboard Update
    # ═══════════════════════════════════════════════════════════════
    print_step(7, "DASHBOARD UPDATE")

    print(f"{Colors.BOLD}The Orchestrator updates the Dashboard...{Colors.END}\n")

    orch.update_dashboard()
    print_success("Dashboard.md updated")

    # Show dashboard
    dashboard = vault_path / 'Dashboard.md'
    print(f"\n{Colors.BOLD}Updated Dashboard Preview:{Colors.END}")
    show_file_content(dashboard, 35)

    pause(2)

    # ═══════════════════════════════════════════════════════════════
    # STEP 8: Complete Workflow
    # ═══════════════════════════════════════════════════════════════
    print_step(8, "COMPLETE WORKFLOW VISUALIZATION")

    print(f"{Colors.BOLD}The full Bronze Tier workflow:{Colors.END}\n")

    workflow = f"""
{Colors.CYAN}┌──────────────────────────────────────────────────────────────────┐
│                    COMPLETE BRONZE TIER WORKFLOW                    │
└──────────────────────────────────────────────────────────────────┘{Colors.END}

  {Colors.YELLOW}1. FILE ARRIVES{Colors.END}
     User drops file in /Inbox

           ↓

  {Colors.YELLOW}2. WATCHER DETECTS{Colors.END}
     FileSystemWatcher sees new file
     → Extracts metadata
     → Computes hash (duplicate detection)
     → Creates action file in /Needs_Action

           ↓

  {Colors.YELLOW}3. ORCHESTRATOR SCANS{Colors.END}
     Scans /Needs_Action for work
     → Claims task (moves to /In_Progress)
     → Prevents double-work via claim-by-move

           ↓

  {Colors.YELLOW}4. CLAUDE CODE PROCESSES{Colors.END}
     Claude reads action file
     → Analyzes content
     → Determines next steps
     → Creates Plan.md if needed
     → Requests approval for sensitive actions

           ↓

  {Colors.YELLOW}5. HUMAN APPROVES (if needed){Colors.END}
     Sensitive actions → /Pending_Approval
     Human reviews and moves to /Approved

           ↓

  {Colors.YELLOW}6. COMPLETION{Colors.END}
     Task complete → moved to /Done
     Dashboard.md updated
     Audit log written

{Colors.CYAN}┌──────────────────────────────────────────────────────────────────┐
│                          SAFETY FEATURES                          │
├──────────────────────────────────────────────────────────────────┤
│  ✅ Dry-run mode (default) - No real actions without explicit     │
│     --live flag                                                 │
│                                                                  │
│  ✅ Claim-by-move - Prevents double-processing via atomic       │
│     file moves                                                  │
│                                                                  │
│  ✅ File-based HITL - Human approval required for sensitive     │
│     actions (moved to /Pending_Approval)                         │
│                                                                  │
│  ✅ Audit logging - All actions logged to /Logs/                │
│                                                                  │
│  ✅ Original preservation - Source files never deleted from     │
│     /Inbox                                                       │
└──────────────────────────────────────────────────────────────────┘{Colors.END}
"""
    print(workflow)

    pause(2)

    # ═══════════════════════════════════════════════════════════════
    # STEP 9: Final Status
    # ═══════════════════════════════════════════════════════════════
    print_step(9, "FINAL VAULT STATUS")

    show_vault_status(vault_path)

    print(f"\n{Colors.BOLD}Files Created During Demo:{Colors.END}")

    # Show what was created
    needs_action = vault_path / 'Needs_Action'
    in_progress = vault_path / 'In_Progress'
    logs = vault_path / 'Logs'

    print(f"\n  {Colors.CYAN}/Needs_Action/{Colors.END}")
    for f in sorted(needs_action.glob('FILE_*.md'))[:5]:
        print(f"    📄 {f.name}")

    print(f"\n  {Colors.CYAN}/In_Progress/{Colors.END}")
    for f in in_progress.glob('*.md'):
        print(f"    📄 {f.name}")

    print(f"\n  {Colors.CYAN}/Logs/{Colors.END}")
    for f in logs.glob('*.log'):
        print(f"    📝 {f.name}")
    for f in logs.glob('*.json'):
        print(f"    📊 {f.name}")

    pause(2)

    # ═══════════════════════════════════════════════════════════════
    # STEP 10: Summary
    # ═══════════════════════════════════════════════════════════════
    print_banner("🎉 DEMO COMPLETE")

    print(f"""
{Colors.BOLD}You have seen the complete Bronze Tier workflow:{Colors.END}

  ✅ {Colors.GREEN}Vault Structure{Colors.END} - 9 folders + Dashboard + Handbook
  ✅ {Colors.GREEN}File Watcher{Colors.END} - Real-time detection with metadata
  ✅ {Colors.GREEN}Orchestrator{Colors.END} - Task claiming and coordination
  ✅ {Colors.GREEN}Action Files{Colors.END} - YAML frontmatter with context
  ✅ {Colors.GREEN}Dashboard{Colors.END} - Live system status
  ✅ {Colors.GREEN}Safety{Colors.END} - Dry-run, HITL, audit logging

{Colors.BOLD}Next Steps:{Colors.END}

  1. Run in continuous mode:
     {Colors.CYAN}$ python3 filesystem_watcher.py --vault ./ai_employee_vault{Colors.END}
     {Colors.CYAN}$ python3 orchestrator.py --vault ./ai_employee_vault{Colors.END}

  2. Use with Claude Code:
     {Colors.CYAN}$ cd ai_employee_vault && claude{Colors.END}
     {Colors.CYAN}> Process all items in Needs_Action{Colors.END}

  3. Upgrade to Silver Tier:
     - Add Gmail Watcher
     - Implement email MCP
     - Add LinkedIn automation

{Colors.BOLD}Documentation:{Colors.END}
  • README.md - Setup instructions
  • BRONZE_TIER_COMPLETE.md - Completion summary
  • Company_Handbook.md - Rules and workflows
  • Skills/file_processor_skill.md - Agent capabilities

{Colors.GREEN}{'─' * 70}{Colors.END}
{Colors.BOLD}🤖 Bronze Tier is ready for the hackathon!{Colors.END}
{Colors.GREEN}{'─' * 70}{Colors.END}
""")

    # Cleanup prompt
    print(f"\n{Colors.YELLOW}Cleanup: Remove demo files? (y/n): {Colors.END}", end='')
    try:
        response = input()
        if response.lower() == 'y':
            # Clean up
            for folder in ['Inbox', 'Needs_Action', 'In_Progress', 'Done']:
                path = vault_path / folder
                for f in path.glob('*'):
                    if f.is_file() and not f.name.startswith('.') and not f.name.startswith('FILE_'):
                        f.unlink()
            print_success("Demo files cleaned up")
    except EOFError:
        print("\n(Demo files kept)")

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n{Colors.YELLOW}Demo interrupted by user{Colors.END}")
        sys.exit(0)
    except Exception as e:
        print(f"\n{Colors.RED}Demo error: {e}{Colors.END}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
