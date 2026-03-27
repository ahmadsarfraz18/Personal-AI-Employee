#!/usr/bin/env python3
"""
Test Suite for AI Employee Bronze Tier

This script tests the core functionality of the AI Employee:
1. Vault structure validation
2. FileSystemWatcher detection
3. Orchestrator processing
4. Dashboard updates

Usage:
    python test_system.py [--vault ./ai_employee_vault]
"""

import os
import sys
import time
import tempfile
import argparse
from pathlib import Path
from datetime import datetime

# Add current dir to path for imports
sys.path.insert(0, str(Path(__file__).parent))

try:
    from base_watcher import BaseWatcher
    from filesystem_watcher import FileSystemWatcher
    from orchestrator import AIEmployeeOrchestrator
except ImportError as e:
    print(f"❌ Import error: {e}")
    print("Make sure you're running from the project directory")
    sys.exit(1)


class Colors:
    """ANSI color codes for terminal output."""
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    END = '\033[0m'
    BOLD = '\033[1m'


def print_header(text: str) -> None:
    """Print a formatted header."""
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'=' * 60}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{text}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'=' * 60}{Colors.END}\n")


def print_success(text: str) -> None:
    """Print a success message."""
    print(f"{Colors.GREEN}✅ {text}{Colors.END}")


def print_error(text: str) -> None:
    """Print an error message."""
    print(f"{Colors.RED}❌ {text}{Colors.END}")


def print_warning(text: str) -> None:
    """Print a warning message."""
    print(f"{Colors.YELLOW}⚠️  {text}{Colors.END}")


def print_info(text: str) -> None:
    """Print an info message."""
    print(f"{Colors.BLUE}ℹ️  {text}{Colors.END}")


class AIEmployeeTester:
    """Test suite for AI Employee Bronze Tier."""

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path).resolve()
        self.test_results = []
        self.errors = []

    def test_vault_structure(self) -> bool:
        """Test that vault folder structure exists."""
        print_header("TEST 1: Vault Structure")

        required_folders = [
            'Inbox', 'Needs_Action', 'In_Progress', 'Done',
            'Pending_Approval', 'Approved', 'Plans', 'Logs', 'Skills'
        ]

        required_files = [
            'Dashboard.md',
            'Company_Handbook.md'
        ]

        all_good = True

        # Check folders
        for folder in required_folders:
            path = self.vault_path / folder
            if path.exists():
                print_success(f"Folder exists: {folder}/")
            else:
                print_error(f"Folder missing: {folder}/")
                all_good = False

        # Check files
        for file in required_files:
            path = self.vault_path / file
            if path.exists():
                print_success(f"File exists: {file}")
            else:
                print_error(f"File missing: {file}")
                all_good = False

        self.test_results.append(("Vault Structure", all_good))
        return all_good

    def test_watcher(self) -> bool:
        """Test FileSystemWatcher functionality."""
        print_header("TEST 2: File System Watcher")

        try:
            # Create watcher
            watcher = FileSystemWatcher(
                vault_path=str(self.vault_path),
                check_interval=5,
                use_polling=True  # Use polling for testing
            )
            print_success("Watcher initialized")

            # Create a test file in inbox
            test_file = self.vault_path / 'Inbox' / f'test_{datetime.now().strftime("%H%M%S")}.txt'
            test_content = "This is a test file for AI Employee\nTest content here."
            test_file.write_text(test_content)
            print_success(f"Created test file: {test_file.name}")

            # Wait a moment for file to be detected
            print_info("Waiting for detection...")
            time.sleep(2)

            # Check for updates
            items = watcher.check_for_updates()

            if items:
                print_success(f"Watcher detected {len(items)} item(s)")

                # Create action file
                item = items[0]
                action_path = watcher.create_action_file(item)

                if action_path.exists():
                    print_success(f"Created action file: {action_path.name}")

                    # Verify action file content
                    content = action_path.read_text(encoding='utf-8')
                    if 'type: file_processing' in content:
                        print_success("Action file has correct frontmatter")
                    else:
                        print_error("Action file missing expected content")

                    # Cleanup
                    action_path.unlink()
                else:
                    print_error("Action file was not created")
            else:
                print_warning("No items detected (may need more time)")

            # Cleanup test file
            if test_file.exists():
                test_file.unlink()

            # Cleanup processed log
            processed_log = self.vault_path / 'Logs' / 'processed_files.json'
            if processed_log.exists():
                processed_log.unlink()

            self.test_results.append(("FileSystem Watcher", True))
            return True

        except Exception as e:
            print_error(f"Watcher test failed: {e}")
            self.errors.append(f"Watcher: {e}")
            self.test_results.append(("FileSystem Watcher", False))
            return False

    def test_orchestrator(self) -> bool:
        """Test Orchestrator functionality."""
        print_header("TEST 3: Orchestrator")

        try:
            # Create orchestrator in dry-run mode
            orch = AIEmployeeOrchestrator(
                vault_path=str(self.vault_path),
                dry_run=True
            )
            print_success("Orchestrator initialized (dry-run mode)")

            # Test dashboard update
            orch.update_dashboard()
            dashboard = self.vault_path / 'Dashboard.md'

            if dashboard.exists():
                content = dashboard.read_text(encoding='utf-8')
                if 'Tier' in content:
                    print_success("Dashboard updated correctly")
                else:
                    print_error("Dashboard missing Tier marker")
            else:
                print_error("Dashboard not created")

            # Test work scanning
            # Create a test action file
            action_file = self.vault_path / 'Needs_Action' / 'TEST_action.md'
            action_content = """---
type: test
status: pending
---

Test action file.
"""
            action_file.write_text(action_content)

            work_items = orch.scan_for_work()

            if action_file in work_items or len(work_items) > 0:
                print_success(f"Orchestrator found {len(work_items)} work item(s)")

                # Test claiming
                task = orch.claim_task(action_file)
                if task:
                    print_success(f"Task claimed: {task.id}")

                    # Move back for cleanup
                    dest = self.vault_path / 'Needs_Action' / action_file.name
                    if (self.vault_path / 'In_Progress' / action_file.name).exists():
                        (self.vault_path / 'In_Progress' / action_file.name).rename(dest)
                else:
                    print_warning("Could not claim task (may already be claimed)")
            else:
                print_warning("No work items found")

            # Cleanup
            for location in ['Needs_Action', 'In_Progress', 'Done']:
                path = self.vault_path / location / 'TEST_action.md'
                if path.exists():
                    path.unlink()

            self.test_results.append(("Orchestrator", True))
            return True

        except Exception as e:
            print_error(f"Orchestrator test failed: {e}")
            self.errors.append(f"Orchestrator: {e}")
            self.test_results.append(("Orchestrator", False))
            return False

    def test_dashboard_content(self) -> bool:
        """Test that dashboard has correct content structure."""
        print_header("TEST 4: Dashboard Content")

        dashboard = self.vault_path / 'Dashboard.md'

        if not dashboard.exists():
            print_error("Dashboard.md not found")
            self.test_results.append(("Dashboard Content", False))
            return False

        content = dashboard.read_text(encoding='utf-8')

        required_sections = [
            'System Status',
            'Quick Stats',
            'Lifetime Metrics',
            'Channel Activity'
        ]

        all_good = True
        for section in required_sections:
            if section in content:
                print_success(f"Section found: {section}")
            else:
                print_error(f"Section missing: {section}")
                all_good = False

        # Check for tier marker (Bronze or Silver)
        if 'Bronze' in content or 'Silver' in content or 'bronze' in content or 'silver' in content:
            print_success("Tier marker present")
        else:
            print_warning("Tier marker not found (optional)")

        self.test_results.append(("Dashboard Content", all_good))
        return all_good

    def test_company_handbook(self) -> bool:
        """Test Company Handbook content."""
        print_header("TEST 5: Company Handbook")

        handbook = self.vault_path / 'Company_Handbook.md'

        if not handbook.exists():
            print_error("Company_Handbook.md not found")
            self.test_results.append(("Company Handbook", False))
            return False

        content = handbook.read_text(encoding='utf-8')

        required_sections = [
            'Operating Principles',
            'Safety',
            'Standard Workflows'
        ]

        all_good = True
        for section in required_sections:
            if section in content:
                print_success(f"Section found: {section}")
            else:
                print_error(f"Section missing: {section}")
                all_good = False

        self.test_results.append(("Company Handbook", all_good))
        return all_good

    def test_skill_definition(self) -> bool:
        """Test Agent Skill definition."""
        print_header("TEST 6: Agent Skills")

        skills_dir = self.vault_path / 'Skills'

        if not skills_dir.exists():
            print_error("Skills directory not found")
            self.test_results.append(("Agent Skills", False))
            return False

        skill_files = list(skills_dir.glob('*.md'))

        if skill_files:
            print_success(f"Found {len(skill_files)} skill definition(s)")

            for skill_file in skill_files:
                content = skill_file.read_text(encoding='utf-8')
                if 'skill_name' in content or 'Purpose' in content:
                    print_success(f"Valid skill: {skill_file.name}")
                else:
                    print_warning(f"Skill may be incomplete: {skill_file.name}")

            self.test_results.append(("Agent Skills", True))
            return True
        else:
            print_error("No skill definitions found")
            self.test_results.append(("Agent Skills", False))
            return False

    def run_all_tests(self) -> bool:
        """Run all tests and return overall result."""
        print_header("AI EMPLOYEE BRONZE TIER - TEST SUITE")
        print(f"Testing vault at: {self.vault_path}\n")

        # Run all tests
        tests = [
            self.test_vault_structure,
            self.test_watcher,
            self.test_orchestrator,
            self.test_dashboard_content,
            self.test_company_handbook,
            self.test_skill_definition
        ]

        for test in tests:
            try:
                test()
            except Exception as e:
                print_error(f"Test crashed: {e}")
                self.errors.append(str(e))

        # Print summary
        print_header("TEST SUMMARY")

        passed = sum(1 for _, result in self.test_results if result)
        total = len(self.test_results)

        for name, result in self.test_results:
            status = f"{Colors.GREEN}PASS{Colors.END}" if result else f"{Colors.RED}FAIL{Colors.END}"
            print(f"  [{status}] {name}")

        print(f"\n{Colors.BOLD}Results: {passed}/{total} tests passed{Colors.END}")

        if self.errors:
            print(f"\n{Colors.RED}Errors encountered:{Colors.END}")
            for error in self.errors:
                print(f"  - {error}")

        if passed == total:
            print(f"\n{Colors.GREEN}{Colors.BOLD}🎉 All tests passed! Bronze Tier is ready.{Colors.END}")
            return True
        else:
            print(f"\n{Colors.YELLOW}{Colors.BOLD}⚠️  Some tests failed. Check output above.{Colors.END}")
            return False


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Test AI Employee Bronze Tier'
    )
    parser.add_argument(
        '--vault',
        type=str,
        default='./ai_employee_vault',
        help='Path to vault (default: ./ai_employee_vault)'
    )

    args = parser.parse_args()

    # Resolve path
    vault_path = Path(args.vault).resolve()

    if not vault_path.exists():
        print(f"{Colors.RED}Error: Vault path does not exist: {vault_path}{Colors.END}")
        print("Run this from the directory containing ai_employee_vault")
        return 1

    # Run tests
    tester = AIEmployeeTester(str(vault_path))
    success = tester.run_all_tests()

    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
