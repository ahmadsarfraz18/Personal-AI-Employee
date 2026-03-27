#!/usr/bin/env python3
"""
Setup Check - Validates environment, installs dependencies, and ensures
the AI Employee Silver Tier is ready to run.

Checks:
    1. Python version >= 3.9
    2. Required packages installed (auto-install if missing)
    3. Claude CLI available on PATH
    4. .env file exists with required keys
    5. Vault directory structure is intact
    6. Skills and Agents auto-created if missing

Usage:
    python setup_check.py
    python setup_check.py --fix          # Auto-fix what can be fixed
    python setup_check.py --vault ./AI_Employee_Vault
"""

import os
import sys
import shutil
import subprocess
from pathlib import Path


# ------------------------------------------------------------------
# Terminal formatting
# ------------------------------------------------------------------

class _C:
    OK = "\033[92m"
    WARN = "\033[93m"
    ERR = "\033[91m"
    INFO = "\033[94m"
    BOLD = "\033[1m"
    END = "\033[0m"


def _ok(msg: str) -> None:
    print(f"  {_C.OK}[OK]{_C.END}   {msg}")


def _warn(msg: str) -> None:
    print(f"  {_C.WARN}[WARN]{_C.END} {msg}")


def _err(msg: str) -> None:
    print(f"  {_C.ERR}[FAIL]{_C.END} {msg}")


def _info(msg: str) -> None:
    print(f"  {_C.INFO}[INFO]{_C.END} {msg}")


# ------------------------------------------------------------------
# Checks
# ------------------------------------------------------------------

REQUIRED_PACKAGES = [
    "watchdog",
    "requests",
    "python-dotenv",
    "pyyaml",
]

# Keys that MUST have a non-empty value for the respective watcher to work.
# The setup_check only verifies that the .env file exists and has the template keys.
ENV_TEMPLATE_KEYS = [
    "VAULT_PATH",
    "DRY_RUN",
    "LOG_LEVEL",
    "CLAUDE_CODE_PATH",
]

ENV_TEMPLATE_CONTENT = """# AI Employee - Silver Tier Environment Configuration
# Copy this file to .env and fill in your values
# NEVER commit .env to version control!

# ==============================================================
# CORE SETTINGS
# ==============================================================

VAULT_PATH=./AI_Employee_Vault
DRY_RUN=true
LOG_LEVEL=INFO
CHECK_INTERVAL=60

# ==============================================================
# CLAUDE CLI
# ==============================================================

CLAUDE_CODE_PATH=claude

# ==============================================================
# GMAIL WATCHER (optional - leave empty to disable)
# ==============================================================
# Create an App Password at https://myaccount.google.com/apppasswords
# Requires 2FA enabled on your Google account.

GMAIL_ADDRESS=
GMAIL_APP_PASSWORD=

# ==============================================================
# WHATSAPP WATCHER (optional)
# ==============================================================
# Default mode is file-drop (no credentials needed).
# Set WHATSAPP_WEBHOOK=true to enable webhook listener mode.

WHATSAPP_WEBHOOK=false
WHATSAPP_WEBHOOK_PORT=5001

# ==============================================================
# LINKEDIN WATCHER (optional)
# ==============================================================
# Default mode is file-drop (no credentials needed).
# For API mode, provide your li_at session cookie.

LINKEDIN_LI_AT=

# ==============================================================
# SECURITY
# ==============================================================

MAX_ACTIONS_PER_HOUR=20
REQUIRE_APPROVAL_FOR_SEND=true
"""


def check_python_version() -> bool:
    """Check Python >= 3.9."""
    v = sys.version_info
    if v >= (3, 9):
        _ok(f"Python {v.major}.{v.minor}.{v.micro}")
        return True
    else:
        _err(f"Python {v.major}.{v.minor}.{v.micro} — requires >= 3.9")
        return False


def check_packages(auto_fix: bool = False) -> bool:
    """Check required Python packages are installed."""
    all_ok = True
    for pkg in REQUIRED_PACKAGES:
        import_name = pkg.replace("-", "_")
        # Special cases for package name vs import name
        if pkg == "python-dotenv":
            import_name = "dotenv"
        elif pkg == "pyyaml":
            import_name = "yaml"

        try:
            __import__(import_name)
            _ok(f"Package: {pkg}")
        except ImportError:
            if auto_fix:
                _info(f"Installing {pkg}...")
                # Use --user and --break-system-packages for externally-managed environments
                result = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--user", "--break-system-packages", pkg],
                    capture_output=True,
                    text=True,
                )
                if result.returncode == 0:
                    _ok(f"Installed: {pkg}")
                else:
                    _err(f"Failed to install {pkg}: {result.stderr.strip()}")
                    all_ok = False
            else:
                _err(f"Missing package: {pkg}  (run with --fix to auto-install)")
                all_ok = False
    return all_ok


def check_claude_cli() -> bool:
    """Check that Claude CLI is available."""
    claude_cmd = os.getenv("CLAUDE_CODE_PATH", "claude")
    path = shutil.which(claude_cmd)
    if path:
        _ok(f"Claude CLI found: {path}")
        return True
    else:
        _warn(f"Claude CLI not found on PATH (command: {claude_cmd})")
        _info("Install with: npm install -g @anthropic-ai/claude-code")
        return False


def check_env_file(vault_parent: Path, auto_fix: bool = False) -> bool:
    """Check that .env exists and has required keys."""
    env_file = vault_parent / ".env"
    template_file = vault_parent / ".env.template"

    # Ensure template exists
    if not template_file.exists() or auto_fix:
        template_file.write_text(ENV_TEMPLATE_CONTENT.strip() + "\n", encoding="utf-8")
        if not template_file.exists():
            _info("Created .env.template")

    if env_file.exists():
        content = env_file.read_text(encoding="utf-8")
        missing = []
        for key in ENV_TEMPLATE_KEYS:
            if key + "=" not in content:
                missing.append(key)
        if missing:
            _warn(f".env missing keys: {', '.join(missing)}")
            return False
        _ok(".env file present with required keys")

        # Security check: make sure no secrets in git
        gitignore = vault_parent / ".gitignore"
        if gitignore.exists():
            gi_content = gitignore.read_text(encoding="utf-8")
            if ".env" in gi_content:
                _ok(".env is in .gitignore")
            else:
                _warn(".env is NOT in .gitignore — secrets may be committed!")
        return True
    else:
        if auto_fix:
            # Copy template to .env
            shutil.copy2(template_file, env_file)
            _info("Created .env from template — please fill in your values")
            return True
        else:
            _err(".env not found (run with --fix to create from template)")
            return False


def check_vault_structure(vault_path: Path, auto_fix: bool = False) -> bool:
    """Check vault folder structure."""
    required_folders = [
        "Inbox", "Needs_Action", "In_Progress", "Done",
        "Pending_Approval", "Approved", "Plans", "Logs",
        "Skills", "Agents",
    ]

    all_ok = True
    for folder in required_folders:
        path = vault_path / folder
        if path.exists():
            _ok(f"Folder: {folder}/")
        elif auto_fix:
            path.mkdir(parents=True, exist_ok=True)
            _info(f"Created folder: {folder}/")
        else:
            _err(f"Missing folder: {folder}/")
            all_ok = False

    # Check key files
    handbook = vault_path / "Company_Handbook.md"
    if handbook.exists():
        _ok("Company_Handbook.md")
    else:
        _warn("Company_Handbook.md missing (will be needed for agent context)")
        all_ok = False

    return all_ok


def check_skills_and_agents(vault_path: Path) -> bool:
    """Verify skills and agents will auto-create (via their loaders)."""
    skills_dir = vault_path / "Skills"
    agents_dir = vault_path / "Agents"

    skill_count = len(list(skills_dir.glob("*.md"))) if skills_dir.exists() else 0
    agent_count = len(list(agents_dir.glob("*.md"))) if agents_dir.exists() else 0

    if skill_count > 0:
        _ok(f"Skills: {skill_count} definition(s) found")
    else:
        _info("No skills found — will be auto-created on first run")

    if agent_count > 0:
        _ok(f"Agents: {agent_count} definition(s) found")
    else:
        _info("No agents found — will be auto-created on first run")

    return True


# ------------------------------------------------------------------
# Main
# ------------------------------------------------------------------

def run_checks(vault_path: Path, auto_fix: bool = False) -> bool:
    """Run all setup checks. Returns True if all critical checks pass."""
    vault_parent = vault_path.parent

    print(f"\n{_C.BOLD}AI Employee Silver Tier — Setup Check{_C.END}")
    print(f"{'=' * 50}\n")

    results = []

    print(f"{_C.BOLD}1. Python Environment{_C.END}")
    results.append(check_python_version())
    print()

    print(f"{_C.BOLD}2. Required Packages{_C.END}")
    results.append(check_packages(auto_fix))
    print()

    print(f"{_C.BOLD}3. Claude CLI{_C.END}")
    results.append(check_claude_cli())
    print()

    print(f"{_C.BOLD}4. Environment File{_C.END}")
    results.append(check_env_file(vault_parent, auto_fix))
    print()

    print(f"{_C.BOLD}5. Vault Structure{_C.END}")
    results.append(check_vault_structure(vault_path, auto_fix))
    print()

    print(f"{_C.BOLD}6. Skills & Agents{_C.END}")
    results.append(check_skills_and_agents(vault_path))
    print()

    # Summary
    passed = sum(results)
    total = len(results)
    print(f"{'=' * 50}")
    if passed == total:
        print(f"{_C.OK}{_C.BOLD}All {total} checks passed. System is ready.{_C.END}")
    else:
        print(f"{_C.WARN}{_C.BOLD}{passed}/{total} checks passed.{_C.END}")
        if not auto_fix:
            print(f"{_C.INFO}Run with --fix to auto-repair what can be fixed.{_C.END}")
    print()

    return passed == total


def main():
    import argparse

    parser = argparse.ArgumentParser(description="AI Employee Silver Tier Setup Check")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--fix", action="store_true", help="Auto-fix issues where possible")
    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()

    if not vault_path.exists() and args.fix:
        vault_path.mkdir(parents=True, exist_ok=True)
        print(f"Created vault directory: {vault_path}")
    elif not vault_path.exists():
        print(f"Vault path does not exist: {vault_path}")
        print("Run with --fix to create it, or specify --vault.")
        return 1

    success = run_checks(vault_path, auto_fix=args.fix)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
