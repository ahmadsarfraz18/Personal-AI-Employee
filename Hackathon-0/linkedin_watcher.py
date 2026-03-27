#!/usr/bin/env python3
"""
LinkedIn Watcher - Monitors LinkedIn messages/notifications via file-drop or API.

Since LinkedIn's API is heavily restricted and requires OAuth + partner approval,
this watcher supports two practical ingestion modes:

1. **File-drop mode** (default): User exports/pastes LinkedIn messages or
   notifications as .txt/.json files into AI_Employee_Vault/Inbox/linkedin/
2. **Cookie-session mode**: Uses li_at session cookie for read-only
   notification polling (use at your own risk per LinkedIn ToS).

Both modes produce standardized task files in Needs_Action/.

Usage:
    # File-drop mode (default, no credentials needed)
    python linkedin_watcher.py --vault ./AI_Employee_Vault

    # Cookie-session mode (requires LINKEDIN_LI_AT in .env)
    python linkedin_watcher.py --vault ./AI_Employee_Vault --api
"""

import os
import re
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional

try:
    import requests
except ImportError:
    requests = None

from base_watcher import BaseWatcher


class LinkedInWatcher(BaseWatcher):
    """
    Watches for LinkedIn messages and notifications.

    Default mode is file-drop for zero-credentials operation.
    """

    CHANNEL = "linkedin"

    def __init__(
        self,
        vault_path: str,
        check_interval: int = 300,
        api_mode: bool = False,
        li_at_cookie: str = "",
    ):
        super().__init__(vault_path, check_interval)

        # File-drop inbox
        self.li_inbox = self.vault_path / "Inbox" / "linkedin"
        self.li_inbox.mkdir(parents=True, exist_ok=True)

        self.api_mode = api_mode
        self.li_at_cookie = li_at_cookie
        self._processed_files: set = set()
        self._seen_notification_ids: set = set()

        self.logger.info(
            f"LinkedInWatcher initialized (mode={'api' if api_mode else 'file-drop'})"
        )

    # ------------------------------------------------------------------
    # BaseWatcher implementation
    # ------------------------------------------------------------------

    def check_for_updates(self) -> List[Dict]:
        items: List[Dict] = []

        # --- File-drop mode ---
        for fpath in sorted(self.li_inbox.iterdir()):
            if not fpath.is_file():
                continue
            if str(fpath) in self._processed_files:
                continue
            if fpath.name.startswith("."):
                continue

            try:
                items.extend(self._parse_linkedin_file(fpath))
                self._processed_files.add(str(fpath))
            except Exception as e:
                self.errors_count += 1
                self.logger.error(f"Failed to parse LinkedIn file {fpath.name}: {e}")

        # --- API / cookie mode ---
        if self.api_mode and self.li_at_cookie:
            try:
                api_items = self._poll_notifications()
                items.extend(api_items)
            except Exception as e:
                self.errors_count += 1
                self.logger.error(f"LinkedIn API poll failed: {e}")

        return items

    def create_action_file(self, item: Dict) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_from = self._sanitize(item.get("from", "unknown"))
        filename = f"LINKEDIN_{timestamp}_{safe_from}.md"
        action_path = self.needs_action / filename

        detected_skill = self._detect_skill(item)
        priority = self._detect_priority(item)
        subject = item.get("subject", f"LinkedIn from {item.get('from', 'Unknown')}")

        body = item.get("body", "")
        if len(body) > 3000:
            body = body[:3000] + "\n\n... (truncated)"

        content = f"""---
Source: linkedin
From: {item.get('from', 'Unknown')}
Subject: {subject}
Timestamp: {item.get('timestamp', datetime.now().isoformat())}
Detected_Skill: {detected_skill}
Priority: {priority}
Type: {item.get('type', 'message')}
---

{body}
"""
        action_path.write_text(content, encoding="utf-8")
        self.logger.info(f"Created action file: {filename}")
        return action_path

    # ------------------------------------------------------------------
    # File parsing
    # ------------------------------------------------------------------

    def _parse_linkedin_file(self, fpath: Path) -> List[Dict]:
        """Parse a LinkedIn export file (.txt or .json)."""
        items: List[Dict] = []
        text = fpath.read_text(encoding="utf-8", errors="replace")

        if fpath.suffix.lower() == ".json":
            try:
                data = json.loads(text)
                if isinstance(data, list):
                    for entry in data:
                        items.append({
                            "from": entry.get("from", entry.get("sender", "Unknown")),
                            "subject": entry.get("subject", "LinkedIn Message"),
                            "body": entry.get("body", entry.get("content", "")),
                            "timestamp": entry.get("timestamp", datetime.now().isoformat()),
                            "type": entry.get("type", "message"),
                        })
                elif isinstance(data, dict):
                    items.append({
                        "from": data.get("from", data.get("sender", "Unknown")),
                        "subject": data.get("subject", "LinkedIn Message"),
                        "body": data.get("body", data.get("content", "")),
                        "timestamp": data.get("timestamp", datetime.now().isoformat()),
                        "type": data.get("type", "message"),
                    })
            except json.JSONDecodeError as e:
                self.logger.error(f"Invalid JSON in {fpath.name}: {e}")
        else:
            # Plain text - treat the whole file as one message
            lines = text.strip().splitlines()
            from_line = ""
            for line in lines[:5]:
                if line.lower().startswith("from:"):
                    from_line = line.split(":", 1)[1].strip()
                    break
            items.append({
                "from": from_line or "Unknown",
                "subject": f"LinkedIn note: {fpath.stem}",
                "body": text,
                "timestamp": datetime.now().isoformat(),
                "type": "message",
            })

        return items

    # ------------------------------------------------------------------
    # API polling (optional)
    # ------------------------------------------------------------------

    def _poll_notifications(self) -> List[Dict]:
        """Poll LinkedIn notifications using session cookie (read-only)."""
        if not requests:
            self.logger.warning("requests library not available, skipping API poll")
            return []

        items: List[Dict] = []
        headers = {
            "Cookie": f"li_at={self.li_at_cookie}",
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json",
        }

        try:
            resp = requests.get(
                "https://www.linkedin.com/voyager/api/notifications/notificationFeedCards",
                headers=headers,
                timeout=15,
            )
            if resp.status_code == 200:
                data = resp.json()
                elements = data.get("elements", [])
                for elem in elements[:10]:
                    nid = elem.get("id", "")
                    if nid in self._seen_notification_ids:
                        continue
                    self._seen_notification_ids.add(nid)

                    items.append({
                        "from": elem.get("actor", {}).get("name", "LinkedIn"),
                        "subject": elem.get("headline", "LinkedIn Notification"),
                        "body": elem.get("subtext", ""),
                        "timestamp": datetime.now().isoformat(),
                        "type": "notification",
                    })
            elif resp.status_code == 401:
                self.logger.warning("LinkedIn session expired. Update LINKEDIN_LI_AT in .env")
            else:
                self.logger.warning(f"LinkedIn API returned {resp.status_code}")
        except requests.RequestException as e:
            self.logger.error(f"LinkedIn API request failed: {e}")

        return items

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _sanitize(text: str) -> str:
        safe = re.sub(r"[^a-zA-Z0-9_\-]", "_", text)
        return safe[:60]

    def _detect_skill(self, item: Dict) -> str:
        body = (item.get("body", "") + " " + item.get("subject", "")).lower()
        if any(w in body for w in ("job", "opportunity", "role", "hiring", "position")):
            return "Task_Prioritization_Skill"
        if any(w in body for w in ("connect", "network", "introduction")):
            return "Client_Communication_Skill"
        return "Social_Media_Response_Skill"

    @staticmethod
    def _detect_priority(item: Dict) -> str:
        body = (item.get("body", "") + " " + item.get("subject", "")).lower()
        if any(w in body for w in ("urgent", "opportunity", "deadline", "interview")):
            return "high"
        return "medium"


# ------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------

def main():
    import argparse
    from dotenv import load_dotenv

    load_dotenv()

    parser = argparse.ArgumentParser(description="AI Employee LinkedIn Watcher (Silver Tier)")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--interval", type=int, default=300)
    parser.add_argument("--api", action="store_true", help="Enable API/cookie polling mode")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()
    if not vault_path.exists():
        print(f"Error: Vault path does not exist: {vault_path}")
        return 1

    li_at = os.getenv("LINKEDIN_LI_AT", "")
    if args.api and not li_at:
        print("Warning: --api mode requires LINKEDIN_LI_AT in .env")
        print("Falling back to file-drop mode.\n")
        args.api = False

    mode = "api" if args.api else "file-drop"
    print(f"LinkedIn Watcher starting (mode: {mode})")
    print(f"Vault: {vault_path}")
    if not args.api:
        print(f"Drop LinkedIn exports into: {vault_path / 'Inbox' / 'linkedin'}")
    print("Press Ctrl+C to stop\n")

    watcher = LinkedInWatcher(
        vault_path=str(vault_path),
        check_interval=args.interval,
        api_mode=args.api,
        li_at_cookie=li_at,
    )

    if args.verbose:
        watcher.logger.setLevel(logging.DEBUG)

    try:
        watcher.run()
    except KeyboardInterrupt:
        print("\nGoodbye!")

    return 0


if __name__ == "__main__":
    exit(main())
