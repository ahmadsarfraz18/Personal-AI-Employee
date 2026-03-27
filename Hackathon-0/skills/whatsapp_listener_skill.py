#!/usr/bin/env python3
"""
WhatsApp Listener Skill - Detects WhatsApp Web messages using Playwright automation.

This skill provides the ability to:
- Monitor WhatsApp Web for new messages
- Detect incoming messages from contacts
- Scrape message content
- Return structured message data for processing

Requires Playwright and WhatsApp Web session.
"""

import os
import re
import json
import logging
import time
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, asdict

try:
    from playwright.sync_api import sync_playwright, Browser, Page, BrowserContext
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False


@dataclass
class WhatsAppMessage:
    """Represents a WhatsApp message."""
    id: str
    from_name: str  # Contact name
    from_number: str  # Phone number
    body: str  # Message text
    timestamp: str
    is_group: bool = False
    group_name: Optional[str] = None


class WhatsAppListenerSkill:
    """
    Skill for monitoring WhatsApp Web using Playwright.

    Requires:
    - Playwright installed (pip install playwright && playwright install chromium)
    - WHATSAPP_SESSION_PATH environment variable (path to saved session)
    - Or manual QR code scan on first run

    Usage:
        skill = WhatsAppListenerSkill()
        messages = skill.check_new_messages()
        for msg in messages:
            print(f"{msg.from_name}: {msg.body}")
    """

    def __init__(
        self,
        vault_path: str = "./AI_Employee_Vault",
        session_path: Optional[str] = None,
        headless: bool = True,
    ):
        """
        Initialize WhatsApp Listener Skill.

        Args:
            vault_path: Path to AI Employee Vault
            session_path: Path to save/restore browser session
            headless: Run browser in headless mode (Note: WhatsApp Web requires non-headless for QR scan)
        """
        self.vault_path = Path(vault_path)
        self.session_path = session_path or os.getenv("WHATSAPP_SESSION_PATH")
        # WhatsApp Web needs to scan QR code - typically requires visible browser
        self.headless = False  # Always require visible for WhatsApp

        # Settings
        self.check_interval = int(os.getenv("WHATSAPP_CHECK_INTERVAL", "60"))

        # Logging
        self.logger = logging.getLogger("WhatsAppListenerSkill")
        self._setup_logging()

        # State
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._seen_messages: set = set()
        self._is_logged_in = False

    def _setup_logging(self) -> None:
        """Configure logging to vault logs folder."""
        if not self.logger.handlers:
            self.logger.setLevel(logging.INFO)
            log_dir = self.vault_path / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            handler = logging.FileHandler(
                log_dir / f"whatsapp_skill_{datetime.now().strftime('%Y%m%d')}.log"
            )
            handler.setFormatter(logging.Formatter(
                "%(asctime)s - %(levelname)s - %(message)s"
            ))
            self.logger.addHandler(handler)

    def _ensure_browser(self) -> bool:
        """Ensure browser is initialized."""
        if not PLAYWRIGHT_AVAILABLE:
            self.logger.error("Playwright not available. Install with: pip install playwright && playwright install chromium")
            return False

        try:
            if self._browser is None:
                self._playwright = sync_playwright().start()
                self._browser = self._playwright.chromium.launch(headless=self.headless)

                # Try to load existing session
                if self.session_path and Path(self.session_path).exists():
                    try:
                        self._context = self._browser.new_context(
                            storage_state=self.session_path
                        )
                        self.logger.info(f"Loaded session from {self.session_path}")
                    except Exception as e:
                        self.logger.warning(f"Failed to load session: {e}")
                        self._context = self._browser.new_context()
                else:
                    self._context = self._browser.new_context()

                # Set viewport for WhatsApp
                self._context.set_viewport_size({"width": 1280, "height": 800})

                self._page = self._context.new_page()

            return True
        except Exception as e:
            self.logger.error(f"Failed to initialize browser: {e}")
            return False

    def _check_login(self) -> bool:
        """Check if logged into WhatsApp Web."""
        try:
            self._page.goto("https://web.whatsapp.com/", wait_until="networkidle", timeout=60000)

            # Wait for either login or main app
            time.sleep(3)

            # Check if QR code is present (not logged in)
            qr_code = self._page.query_selector('div[aria-label="Scan this QR code"]')
            if qr_code:
                self.logger.info("Not logged in - QR code displayed")
                self.logger.info("Please scan the QR code with your phone")
                self._is_logged_in = False
                return False

            # Check for main app elements
            main_app = self._page.query_selector('#side')
            if main_app:
                self.logger.info("Logged in to WhatsApp Web")
                self._is_logged_in = True

                # Save session for next time
                if self.session_path:
                    self._context.storage_state(path=self.session_path)
                    self.logger.info(f"Session saved to {self.session_path}")

                return True

            return False

        except Exception as e:
            self.logger.error(f"Failed to check login status: {e}")
            return False

    def wait_for_login(self, timeout: int = 120) -> bool:
        """Wait for user to scan QR code."""
        self.logger.info("Waiting for QR code scan...")
        start_time = time.time()

        while time.time() - start_time < timeout:
            if self._check_login():
                return True
            time.sleep(5)

        self.logger.error("Timeout waiting for QR code scan")
        return False

    def check_new_messages(self) -> List[WhatsAppMessage]:
        """
        Check for new messages on WhatsApp Web.

        Returns:
            List of WhatsAppMessage objects
        """
        if not self._ensure_browser():
            return []

        messages = []

        try:
            # Check login
            if not self._is_logged_in:
                if not self._check_login():
                    # Try to use saved session or wait for login
                    if not self.session_path or not Path(self.session_path).exists():
                        self.logger.warning("Not logged in. Run wait_for_login() first or provide session path.")
                        return []

            # Go to main chat list
            self._page.goto("https://web.whatsapp.com/", wait_until="networkidle", timeout=30000)
            time.sleep(2)

            # Parse recent chats
            messages = self._parse_chats()

            self.logger.info(f"Found {len(messages)} chat(s) with recent activity")

        except Exception as e:
            self.logger.error(f"Error checking messages: {e}")

        # Log the action
        self._log_action("check_messages", {"count": len(messages)})

        return messages

    def _parse_chats(self) -> List[WhatsAppMessage]:
        """Parse recent chats and their last messages."""
        messages = []

        try:
            # Look for chat list items
            selectors = [
                'div[tabindex="-1"]',  # Main chat items
                '.focusable-list-item',  # Alternative
                '_1o1G8',  # WhatsApp class
            ]

            items = []
            for sel in selectors:
                items = self._page.query_selector_all(sel)
                if len(items) > 5:  # Make sure we have real chats
                    break

            # Process first 20 chats
            for item in items[:20]:
                try:
                    # Check if this chat has unread messages (unread indicator)
                    unread = item.query_selector('span[aria-label="Unread"]')
                    if not unread:
                        continue  # Skip already read chats

                    # Get contact name
                    title = item.query_selector('span[dir="auto"]')
                    if not title:
                        continue
                    from_name = title.inner_text().strip()

                    # Skip group notifications and status updates
                    if from_name in ["Status", "Status updates"]:
                        continue

                    # Get last message preview
                    preview_sel = item.query_selector('div[class*="message"]')
                    body = preview_sel.inner_text().strip() if preview_sel else ""

                    # Get timestamp
                    time_sel = item.query_selector('span[class*="time"]')
                    timestamp = time_sel.inner_text().strip() if time_sel else datetime.now().isoformat()

                    # Generate unique ID
                    msg_id = f"{from_name}_{timestamp}"

                    if msg_id not in self._seen_messages:
                        msg = WhatsAppMessage(
                            id=msg_id,
                            from_name=from_name,
                            from_number="",
                            body=body,
                            timestamp=timestamp,
                        )
                        messages.append(msg)
                        self._seen_messages.add(msg_id)

                except Exception as e:
                    self.logger.debug(f"Failed to parse chat: {e}")

        except Exception as e:
            self.logger.error(f"Error parsing chats: {e}")

        return messages

    def open_chat(self, contact_name: str) -> List[WhatsAppMessage]:
        """Open a specific chat and get messages."""
        messages = []

        if not self._ensure_browser() or not self._is_logged_in:
            return messages

        try:
            # Search for contact
            search_box = self._page.query_selector('#side .focusable-list-item')
            if not search_box:
                # Click on search
                search_btn = self._page.query_selector('[aria-label="Search or start new chat"]')
                if search_btn:
                    search_btn.click()
                    time.sleep(1)

            # Type contact name
            self._page.fill('div[contenteditable="true"][data-tab="3"]', contact_name)
            time.sleep(1)

            # Click on first result
            result = self._page.query_selector('div[tabindex="-1"]')
            if result:
                result.click()
                time.sleep(2)

                # Parse messages in chat
                messages = self._parse_chat_messages(contact_name)

        except Exception as e:
            self.logger.error(f"Error opening chat: {e}")

        return messages

    def _parse_chat_messages(self, contact_name: str) -> List[WhatsAppMessage]:
        """Parse messages in an open chat."""
        messages = []

        try:
            # Look for message bubbles
            selectors = [
                'div[class*="message-"]',
                '.message.focusable-list-item',
                '_1Gy50',  # WhatsApp message class
            ]

            items = []
            for sel in selectors:
                items = self._page.query_selector_all(sel)
                if items:
                    break

            for item in items[-20:]:  # Get last 20 messages
                try:
                    # Determine if sent or received
                    is_incoming = "incoming" in item.get_attribute("class") or ""

                    # Get message text
                    text_sel = item.query_selector('span[class*="selectable-text"]')
                    if not text_sel:
                        continue

                    body = text_sel.inner_text().strip()

                    # Skip empty or status messages
                    if not body or body.startswith("~"):
                        continue

                    # Get timestamp
                    time_sel = item.query_selector('span[class*="timestamp"]')
                    timestamp = time_sel.inner_text().strip() if time_sel else datetime.now().isoformat()

                    msg = WhatsAppMessage(
                        id=f"{contact_name}_{timestamp}",
                        from_name=contact_name if is_incoming else "Me",
                        from_number="",
                        body=body,
                        timestamp=timestamp,
                    )
                    messages.append(msg)

                except Exception:
                    pass

        except Exception as e:
            self.logger.error(f"Error parsing chat messages: {e}")

        return messages

    def send_message(self, contact_name: str, message: str) -> bool:
        """Send a message to a contact."""
        if not self._ensure_browser() or not self._is_logged_in:
            return False

        try:
            # Search for contact
            self._page.goto("https://web.whatsapp.com/", wait_until="networkidle", timeout=30000)
            time.sleep(2)

            # Use search to find contact
            search_input = self._page.query_selector('div[contenteditable="true"][data-tab="3"]')
            if not search_input:
                self.logger.error("Could not find search input")
                return False

            search_input.click()
            time.sleep(0.5)
            self._page.keyboard.type(contact_name, delay=50)
            time.sleep(1)

            # Click on first result
            result = self._page.query_selector('div[tabindex="-1"]')
            if result:
                result.click()
                time.sleep(1)

                # Type message
                msg_box = self._page.query_selector('div[contenteditable="true"][data-tab="1"]')
                if msg_box:
                    msg_box.click()
                    self._page.keyboard.type(message, delay=30)
                    time.sleep(0.5)

                    # Send (press enter)
                    self._page.keyboard.press("Enter")
                    time.sleep(1)

                    self.logger.info(f"Message sent to {contact_name}")
                    self._log_action("send_message", {"to": contact_name, "message": message[:50]})
                    return True

        except Exception as e:
            self.logger.error(f"Error sending message: {e}")

        return False

    def close(self) -> None:
        """Close browser and cleanup."""
        try:
            if self._page:
                self._page.close()
            if self._context:
                self._context.close()
            if self._browser:
                self._browser.close()
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass
        finally:
            self._page = None
            self._context = None
            self._browser = None
            self._playwright = None

    def _log_action(self, action: str, details: Dict) -> None:
        """Log action to vault logs."""
        try:
            log_file = self.vault_path / "logs" / "whatsapp_skill_actions.json"
            logs = []

            if log_file.exists():
                with open(log_file, 'r') as f:
                    logs = json.load(f)

            logs.append({
                "timestamp": datetime.now().isoformat(),
                "action": action,
                "details": details,
            })

            with open(log_file, 'w') as f:
                json.dump(logs, f, indent=2)

        except Exception as e:
            self.logger.error(f"Failed to log action: {e}")

    def get_stats(self) -> Dict:
        """Get skill statistics."""
        return {
            "skill": "WhatsAppListenerSkill",
            "playwright_available": PLAYWRIGHT_AVAILABLE,
            "session_loaded": bool(self.session_path and Path(self.session_path).exists()),
            "is_logged_in": self._is_logged_in,
            "seen_messages": len(self._seen_messages),
        }

    def __enter__(self):
        """Context manager entry."""
        self._ensure_browser()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()


# CLI for standalone testing
def main():
    import argparse

    parser = argparse.ArgumentParser(description="WhatsApp Listener Skill")
    parser.add_argument("--vault", default="./AI_Employee_Vault", help="Vault path")
    parser.add_argument("--session", help="Session file path")
    parser.add_argument("--wait-login", action="store_true", help="Wait for QR scan")
    args = parser.parse_args()

    with WhatsAppListenerSkill(
        vault_path=args.vault,
        session_path=args.session,
    ) as skill:
        if args.wait_login:
            if skill.wait_for_login():
                print("Successfully logged in!")
            else:
                print("Failed to log in within timeout")
                return 1

        messages = skill.check_new_messages()

        print(f"\nFound {len(messages)} unread chat(s):\n")
        for i, msg in enumerate(messages, 1):
            print(f"{i}. {msg.from_name}")
            print(f"   {msg.body[:100]}...")
            print()

    return 0


if __name__ == "__main__":
    exit(main())
