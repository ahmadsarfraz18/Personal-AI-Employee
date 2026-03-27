#!/usr/bin/env python3
"""
LinkedIn Notifier Skill - Detects LinkedIn notifications and messages using Playwright.

This skill provides the ability to:
- Monitor LinkedIn notifications via browser automation
- Detect new messages, connection requests, and activity
- Scrape notification content
- Return structured notification data for processing

Requires Playwright and a logged-in session.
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
class LinkedInNotification:
    """Represents a LinkedIn notification."""
    id: str
    type: str  # message, connection_request, mention, like, comment, etc.
    actor: str  # Who triggered the notification
    content: str  # Notification text
    timestamp: str
    link: str  # Link to the notification
    is_unread: bool = True


class LinkedInNotifierSkill:
    """
    Skill for monitoring LinkedIn notifications using Playwright.

    Requires:
    - Playwright installed (pip install playwright && playwright install chromium)
    - LINKEDIN_SESSION_PATH environment variable (path to saved session)
    - Or automatic login via LINKEDIN_EMAIL and LINKEDIN_PASSWORD

    Usage:
        skill = LinkedInNotifierSkill()
        notifications = skill.check_notifications()
        for notif in notifications:
            print(f"{notif.actor}: {notif.content}")
    """

    def __init__(
        self,
        vault_path: str = "./AI_Employee_Vault",
        session_path: Optional[str] = None,
        headless: bool = True,
    ):
        """
        Initialize LinkedIn Notifier Skill.

        Args:
            vault_path: Path to AI Employee Vault
            session_path: Path to save/restore browser session
            headless: Run browser in headless mode
        """
        self.vault_path = Path(vault_path)
        self.session_path = session_path or os.getenv("LINKEDIN_SESSION_PATH")
        self.headless = headless

        # Credentials (for login if no session)
        self.email = os.getenv("LINKEDIN_EMAIL")
        self.password = os.getenv("LINKEDIN_PASSWORD")

        # Settings
        self.check_interval = int(os.getenv("LINKEDIN_CHECK_INTERVAL", "300"))

        # Logging
        self.logger = logging.getLogger("LinkedInNotifierSkill")
        self._setup_logging()

        # State
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._seen_notifications: set = set()

    def _setup_logging(self) -> None:
        """Configure logging to vault logs folder."""
        if not self.logger.handlers:
            self.logger.setLevel(logging.INFO)
            log_dir = self.vault_path / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            handler = logging.FileHandler(
                log_dir / f"linkedin_skill_{datetime.now().strftime('%Y%m%d')}.log"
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
                        self._context = self._browser.new_context()
                        self._context = self._browser.new_context(
                            storage_state=self.session_path
                        )
                        self.logger.info(f"Loaded session from {self.session_path}")
                    except Exception as e:
                        self.logger.warning(f"Failed to load session: {e}")
                        self._context = self._browser.new_context()
                else:
                    self._context = self._browser.new_context()

                self._page = self._context.new_page()

            return True
        except Exception as e:
            self.logger.error(f"Failed to initialize browser: {e}")
            return False

    def _login_if_needed(self) -> bool:
        """Login to LinkedIn if not already logged in."""
        try:
            self._page.goto("https://www.linkedin.com/feed", wait_until="networkidle", timeout=30000)

            # Check if logged in
            if "signin" in self._page.url.lower():
                self.logger.info("Not logged in, attempting login...")
                return self._login()
            return True
        except Exception as e:
            self.logger.error(f"Failed to check/login: {e}")
            return False

    def _login(self) -> bool:
        """Login to LinkedIn with credentials."""
        if not self.email or not self.password:
            self.logger.error("No LinkedIn credentials. Set LINKEDIN_EMAIL and LINKEDIN_PASSWORD")
            return False

        try:
            self._page.goto("https://www.linkedin.com/login", wait_until="networkidle")

            # Fill login form
            self._page.fill('#username', self.email)
            self._page.fill('#password', self.password)
            self._page.click('button[type="submit"]')

            # Wait for redirect
            time.sleep(3)

            if "feed" in self._page.url:
                self.logger.info("Login successful")
                # Save session
                if self.session_path:
                    self._context.storage_state(path=self.session_path)
                    self.logger.info(f"Session saved to {self.session_path}")
                return True
            else:
                self.logger.error("Login failed")
                return False

        except Exception as e:
            self.logger.error(f"Login error: {e}")
            return False

    def check_notifications(self) -> List[LinkedInNotification]:
        """
        Check for new LinkedIn notifications.

        Returns:
            List of LinkedInNotification objects
        """
        if not self._ensure_browser():
            return []

        notifications = []

        try:
            if not self._login_if_needed():
                self.logger.error("Not logged in to LinkedIn")
                return []

            # Go to notifications page
            self._page.goto("https://www.linkedin.com/notifications/", wait_until="networkidle", timeout=30000)
            time.sleep(2)

            # Parse notifications
            notifications = self._parse_notifications()

            self.logger.info(f"Found {len(notifications)} notification(s)")

        except Exception as e:
            self.logger.error(f"Error checking notifications: {e}")

        # Log the action
        self._log_action("check_notifications", {"count": len(notifications)})

        return notifications

    def _parse_notifications(self) -> List[LinkedInNotification]:
        """Parse notifications from the page."""
        notifications = []

        try:
            # Try different selectors for notifications
            selectors = [
                ".feed-shared-update-v2",
                ".notification-item",
                ".artdeco-list__item",
                "li[data-test-notification]",
            ]

            items = []
            for sel in selectors:
                items = self._page.query_selector_all(sel)
                if items:
                    break

            for item in items[:20]:  # Limit to 20
                try:
                    notif = self._extract_notification(item)
                    if notif and notif.id not in self._seen_notifications:
                        notifications.append(notif)
                        self._seen_notifications.add(notif.id)
                except Exception as e:
                    self.logger.debug(f"Failed to parse notification: {e}")

        except Exception as e:
            self.logger.error(f"Error parsing notifications: {e}")

        return notifications

    def _extract_notification(self, element) -> Optional[LinkedInNotification]:
        """Extract notification data from element."""
        try:
            # Get notification ID
            notif_id = element.get_attribute("data-id") or str(hash(element.inner_text()))

            # Get actor name
            actor = "Unknown"
            actor_sel = element.query_selector(".actor-name, .update-components-actor-name, .feed-shared-actor__name")
            if actor_sel:
                actor = actor_sel.inner_text().strip()

            # Get content
            content = ""
            content_sel = element.query_selector(".feed-shared-update-v2__description, .notification-body")
            if content_sel:
                content = content_sel.inner_text().strip()

            # Get timestamp
            timestamp = ""
            time_sel = element.query_selector(".time-badge, .feed-shared-actor__sub-description, .notification-time")
            if time_sel:
                timestamp = time_sel.inner_text().strip()

            # Get link
            link = ""
            link_sel = element.query_selector("a")
            if link_sel:
                href = link_sel.get_attribute("href")
                if href:
                    link = href if href.startswith("http") else f"https://www.linkedin.com{href}"

            # Determine type
            notif_type = "activity"
            text = (actor + " " + content).lower()
            if "message" in text:
                notif_type = "message"
            elif "connection request" in text or "connected" in text:
                notif_type = "connection"
            elif "like" in text:
                notif_type = "like"
            elif "comment" in text:
                notif_type = "comment"
            elif "mention" in text:
                notif_type = "mention"

            return LinkedInNotification(
                id=notif_id,
                type=notif_type,
                actor=actor,
                content=content or timestamp,
                timestamp=timestamp or datetime.now().isoformat(),
                link=link,
            )

        except Exception as e:
            self.logger.debug(f"Failed to extract notification: {e}")
            return None

    def check_messages(self) -> List[Dict]:
        """
        Check for new LinkedIn messages.

        Returns:
            List of message dictionaries
        """
        messages = []

        if not self._ensure_browser():
            return messages

        try:
            if not self._login_if_needed():
                return messages

            # Go to messages
            self._page.goto("https://www.linkedin.com/messaging/", wait_until="networkidle", timeout=30000)
            time.sleep(2)

            # Parse conversations
            messages = self._parse_messages()

            self.logger.info(f"Found {len(messages)} message(s)")

        except Exception as e:
            self.logger.error(f"Error checking messages: {e}")

        self._log_action("check_messages", {"count": len(messages)})

        return messages

    def _parse_messages(self) -> List[Dict]:
        """Parse messages from the page."""
        messages = []

        try:
            # Look for conversation items
            selectors = [
                ".msg-conversation-list-item",
                ".msg-thread",
                "[data-test-message-thread]",
            ]

            items = []
            for sel in selectors:
                items = self._page.query_selector_all(sel)
                if items:
                    break

            for item in items[:10]:
                try:
                    name_sel = item.query_selector(".msg-conversation-list-item__name, .msg-thread__participant-names")
                    preview_sel = item.query_selector(".msg-conversation-list-item__message-body, .msg-thread__latest-message")

                    if name_sel:
                        messages.append({
                            "from": name_sel.inner_text().strip(),
                            "preview": preview_sel.inner_text().strip() if preview_sel else "",
                            "timestamp": "",
                        })
                except Exception:
                    pass

        except Exception as e:
            self.logger.error(f"Error parsing messages: {e}")

        return messages

    def get_connection_requests(self) -> List[Dict]:
        """Get pending connection requests."""
        requests_list = []

        if not self._ensure_browser():
            return requests_list

        try:
            if not self._login_if_needed():
                return requests_list

            # Go to connections page
            self._page.goto("https://www.linkedin.com/mynetwork/invitation-manager/", wait_until="networkidle", timeout=30000)
            time.sleep(2)

            # Parse pending requests
            selectors = [".invitation-card", ".mn-invitation-card"]
            items = []
            for sel in selectors:
                items = self._page.query_selector_all(sel)
                if items:
                    break

            for item in items:
                try:
                    name_sel = item.query_selector(".invitation-card__name, .mn-person-card__name")
                    if name_sel:
                        requests_list.append({
                            "name": name_sel.inner_text().strip(),
                            "message": "",
                        })
                except Exception:
                    pass

            self.logger.info(f"Found {len(requests_list)} connection request(s)")

        except Exception as e:
            self.logger.error(f"Error getting connections: {e}")

        return requests_list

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
            log_file = self.vault_path / "logs" / "linkedin_skill_actions.json"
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
            "skill": "LinkedInNotifierSkill",
            "playwright_available": PLAYWRIGHT_AVAILABLE,
            "session_loaded": bool(self.session_path and Path(self.session_path).exists()),
            "configured": bool(self.session_path or (self.email and self.password)),
            "seen_notifications": len(self._seen_notifications),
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

    parser = argparse.ArgumentParser(description="LinkedIn Notifier Skill")
    parser.add_argument("--vault", default="./AI_Employee_Vault", help="Vault path")
    parser.add_argument("--session", help="Session file path")
    parser.add_argument("--headless", action="store_true", default=True)
    parser.add_argument("--no-headless", dest="headless", action="store_false")
    args = parser.parse_args()

    with LinkedInNotifierSkill(
        vault_path=args.vault,
        session_path=args.session,
        headless=args.headless,
    ) as skill:
        notifications = skill.check_notifications()

        print(f"\nFound {len(notifications)} notification(s):\n")
        for i, notif in enumerate(notifications, 1):
            print(f"{i}. [{notif.type}] {notif.actor}")
            print(f"   {notif.content}")
            print()

    return 0


if __name__ == "__main__":
    exit(main())
