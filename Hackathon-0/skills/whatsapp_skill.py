#!/usr/bin/env python3
"""
WhatsApp Skill Implementation.

Provides WhatsApp messaging capabilities.
"""

import os
import json
import time
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime
import requests

from error_handler import retry_with_backoff, FailureCategory, handle_failure, ActionQueue
from audit_logger import AuditLogger


class WhatsAppSkill:
    """Skill for sending and receiving WhatsApp messages."""

    def __init__(self, vault_path: str = "./AI_Employee_Vault"):
        self.vault_path = Path(vault_path)
        self.api_url = os.getenv("WHATSAPP_API_URL", "http://localhost:8080")
        self.enabled = os.getenv("WHATSAPP_ENABLED", "false").lower() == "true"
        self.session_path = os.getenv("WHATSAPP_SESSION_PATH", "./whatsapp_session.json")
        self.audit_logger = AuditLogger(vault_path)
        self.action_queue = ActionQueue(vault_path)

    @retry_with_backoff(max_retries=3, base_delay=1.0)
    def send_message(
        self,
        to: str,
        message: str,
    ) -> Dict[str, Any]:
        """
        Send a WhatsApp message.

        Args:
            to: Recipient phone number (with country code, e.g., +1234567890)
            message: Message text

        Returns:
            Dict with success status and message ID
        """
        if not self.enabled:
            return {"success": False, "error": "WhatsApp is not enabled"}

        try:
            # Using a mock API endpoint - in production this would be actual WhatsApp API
            response = requests.post(
                f"{self.api_url}/send",
                json={
                    "phone": to,
                    "message": message,
                },
                timeout=30,
            )

            if response.status_code == 200:
                data = response.json()

                self.audit_logger.log_action(
                    action="send_whatsapp",
                    actor="WhatsApp_Agent",
                    actor_type="ai_agent",
                    parameters={"to": to, "message_length": len(message)},
                    result="success",
                    source="whatsapp",
                )

                return {"success": True, "message_id": data.get("message_id")}
            else:
                raise Exception(f"API returned {response.status_code}")

        except Exception as e:
            failure_type = FailureCategory.categorize(exception=e)

            # Try graceful degradation
            handle_failure(
                failure_type,
                {
                    "action_type": "send_whatsapp",
                    "parameters": {"to": to, "message": message},
                    "vault_path": str(self.vault_path),
                    "error": str(e),
                },
                action_queue=self.action_queue,
            )

            self.audit_logger.log_error("send_whatsapp", "WhatsApp_Agent", e, {"to": to})

            return {"success": False, "error": str(e), "failure_type": failure_type.value}

    def send_media(
        self,
        to: str,
        media_path: str,
        caption: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Send a media message (image, video, document).

        Args:
            to: Recipient phone number
            media_path: Path to media file
            caption: Optional caption

        Returns:
            Dict with success status
        """
        if not self.enabled:
            return {"success": False, "error": "WhatsApp is not enabled"}

        try:
            with open(media_path, 'rb') as f:
                files = {'file': f}
                data = {
                    'phone': to,
                    'caption': caption or '',
                }
                response = requests.post(
                    f"{self.api_url}/send_media",
                    data=data,
                    files=files,
                    timeout=60,
                )

            if response.status_code == 200:
                self.audit_logger.log_action(
                    action="send_whatsapp_media",
                    actor="WhatsApp_Agent",
                    actor_type="ai_agent",
                    parameters={"to": to, "media_path": media_path},
                    result="success",
                    source="whatsapp",
                )
                return {"success": True}

            raise Exception(f"API returned {response.status_code}")

        except Exception as e:
            self.audit_logger.log_error("send_whatsapp_media", "WhatsApp_Agent", e)
            return {"success": False, "error": str(e)}

    def get_messages(
        self,
        since: Optional[datetime] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """
        Get recent messages.

        Args:
            since: Only get messages since this time
            limit: Maximum number of messages

        Returns:
            List of message dicts
        """
        if not self.enabled:
            return []

        try:
            params = {"limit": limit}
            if since:
                params["since"] = since.isoformat()

            response = requests.get(
                f"{self.api_url}/messages",
                params=params,
                timeout=30,
            )

            if response.status_code == 200:
                messages = response.json()

                self.audit_logger.log_action(
                    action="get_whatsapp_messages",
                    actor="WhatsApp_Agent",
                    actor_type="ai_agent",
                    parameters={"count": len(messages)},
                    result="success",
                    source="whatsapp",
                )

                return messages

        except Exception as e:
            self.audit_logger.log_error("get_whatsapp_messages", "WhatsApp_Agent", e)

        return []

    def get_conversations(self) -> List[Dict[str, Any]]:
        """Get all active conversations."""
        if not self.enabled:
            return []

        try:
            response = requests.get(
                f"{self.api_url}/conversations",
                timeout=30,
            )

            if response.status_code == 200:
                return response.json()

        except Exception as e:
            self.audit_logger.log_error("get_whatsapp_conversations", "WhatsApp_Agent", e)

        return []


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="WhatsApp Skill Test")
    parser.add_argument("--to", type=str, required=True)
    parser.add_argument("--message", type=str, required=True)
    args = parser.parse_args()

    skill = WhatsAppSkill()
    result = skill.send_message(args.to, args.message)
    print(result)