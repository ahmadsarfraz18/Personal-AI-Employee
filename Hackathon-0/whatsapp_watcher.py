#!/usr/bin/env python3
"""
WhatsApp Watcher - Monitors WhatsApp messages via file-drop or webhook.

Since direct WhatsApp API access requires a Business account and Meta approval,
this watcher supports two practical ingestion modes:

1. **File-drop mode** (default): User exports WhatsApp chats as .txt files
   and drops them into AI_Employee_Vault/Inbox/whatsapp/
2. **Webhook mode**: A lightweight HTTP listener receives forwarded messages
   from a WhatsApp-to-webhook bridge (e.g., Baileys, whatsapp-web.js relay).

Both modes produce standardized task files in Needs_Action/.

Usage:
    # File-drop mode (default, no credentials needed)
    python whatsapp_watcher.py --vault ./AI_Employee_Vault

    # Webhook listener mode
    python whatsapp_watcher.py --vault ./AI_Employee_Vault --webhook --port 5001
"""

import os
import re
import json
import logging
import threading
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional
from http.server import HTTPServer, BaseHTTPRequestHandler

from base_watcher import BaseWatcher


# ------------------------------------------------------------------
# WhatsApp chat-export parser
# ------------------------------------------------------------------

_WA_LINE_RE = re.compile(
    r"^\[?(\d{1,2}/\d{1,2}/\d{2,4},?\s*\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM|am|pm)?)\]?\s*-?\s*(.+?):\s(.+)$"
)


def parse_whatsapp_export(text: str) -> List[Dict]:
    """Parse a WhatsApp exported .txt chat file into message dicts."""
    messages: List[Dict] = []
    for line in text.splitlines():
        m = _WA_LINE_RE.match(line.strip())
        if m:
            messages.append({
                "timestamp": m.group(1).strip(),
                "from": m.group(2).strip(),
                "body": m.group(3).strip(),
            })
    return messages


# ------------------------------------------------------------------
# Webhook HTTP handler
# ------------------------------------------------------------------

class _WebhookHandler(BaseHTTPRequestHandler):
    """Receives POST requests with WhatsApp message payloads."""

    watcher: "WhatsAppWatcher"  # set dynamically on the class

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            payload = json.loads(raw)

            # Expect: {"from": "...", "body": "...", "timestamp": "..."}
            if isinstance(payload, dict) and "body" in payload:
                self.watcher._webhook_queue.append(payload)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')
            else:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b'{"error":"invalid payload"}')
        except Exception:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b'{"error":"internal"}')

    def log_message(self, format, *args):
        """Suppress default access logs."""
        pass


# ------------------------------------------------------------------
# WhatsAppWatcher
# ------------------------------------------------------------------

class WhatsAppWatcher(BaseWatcher):
    """
    Watches for WhatsApp messages through file-drop or webhook ingestion.
    """

    CHANNEL = "whatsapp"

    def __init__(
        self,
        vault_path: str,
        check_interval: int = 60,
        webhook_mode: bool = False,
        webhook_port: int = 5001,
    ):
        super().__init__(vault_path, check_interval)

        # File-drop inbox
        self.wa_inbox = self.vault_path / "Inbox" / "whatsapp"
        self.wa_inbox.mkdir(parents=True, exist_ok=True)

        # Webhook support
        self.webhook_mode = webhook_mode
        self.webhook_port = webhook_port
        self._webhook_queue: List[Dict] = []
        self._http_server: Optional[HTTPServer] = None
        self._http_thread: Optional[threading.Thread] = None

        # Track processed export files
        self._processed_exports: set = set()

        self.logger.info(
            f"WhatsAppWatcher initialized (mode={'webhook' if webhook_mode else 'file-drop'})"
        )

    # ------------------------------------------------------------------
    # Webhook lifecycle
    # ------------------------------------------------------------------

    def _start_webhook_server(self) -> None:
        """Start HTTP server in background thread."""
        handler = type("Handler", (_WebhookHandler,), {"watcher": self})
        self._http_server = HTTPServer(("0.0.0.0", self.webhook_port), handler)
        self._http_thread = threading.Thread(target=self._http_server.serve_forever, daemon=True)
        self._http_thread.start()
        self.logger.info(f"Webhook listener started on port {self.webhook_port}")

    def _stop_webhook_server(self) -> None:
        if self._http_server:
            self._http_server.shutdown()
            self._http_server = None

    # ------------------------------------------------------------------
    # BaseWatcher implementation
    # ------------------------------------------------------------------

    def pre_check(self) -> bool:
        """Start webhook server on first cycle if in webhook mode."""
        if self.webhook_mode and self._http_server is None:
            self._start_webhook_server()
        return True

    def check_for_updates(self) -> List[Dict]:
        """
        Collect messages from file-drop exports and/or webhook queue.
        """
        items: List[Dict] = []

        # --- File-drop mode ---
        for txt_file in sorted(self.wa_inbox.glob("*.txt")):
            if str(txt_file) in self._processed_exports:
                continue
            try:
                text = txt_file.read_text(encoding="utf-8", errors="replace")
                messages = parse_whatsapp_export(text)
                if messages:
                    # Group all messages from one export as a single task
                    items.append({
                        "source_file": txt_file.name,
                        "from": messages[0]["from"],
                        "messages": messages,
                        "message_count": len(messages),
                        "body": "\n".join(f"[{m['timestamp']}] {m['from']}: {m['body']}" for m in messages[-20:]),
                    })
                self._processed_exports.add(str(txt_file))
            except Exception as e:
                self.errors_count += 1
                self.logger.error(f"Failed to parse WhatsApp export {txt_file.name}: {e}")

        # --- Webhook mode ---
        if self._webhook_queue:
            queued = self._webhook_queue.copy()
            self._webhook_queue.clear()
            for msg in queued:
                items.append({
                    "from": msg.get("from", "Unknown"),
                    "body": msg.get("body", ""),
                    "message_count": 1,
                    "messages": [msg],
                })

        return items

    def create_action_file(self, item: Dict) -> Path:
        """Create standardized task file from WhatsApp messages."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_from = self._sanitize(item.get("from", "unknown"))
        filename = f"WHATSAPP_{timestamp}_{safe_from}.md"
        action_path = self.needs_action / filename

        detected_skill = self._detect_skill(item)
        priority = self._detect_priority(item)
        subject = f"WhatsApp from {item.get('from', 'Unknown')} ({item.get('message_count', 1)} msgs)"

        body = item.get("body", "")
        if len(body) > 3000:
            body = body[:3000] + "\n\n... (truncated)"

        content = f"""---
Source: whatsapp
From: {item.get('from', 'Unknown')}
Subject: {subject}
Timestamp: {datetime.now().isoformat()}
Detected_Skill: {detected_skill}
Priority: {priority}
Message_Count: {item.get('message_count', 1)}
---

{body}
"""
        action_path.write_text(content, encoding="utf-8")
        self.logger.info(f"Created action file: {filename}")
        return action_path

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _sanitize(text: str) -> str:
        safe = re.sub(r"[^a-zA-Z0-9_\-]", "_", text)
        return safe[:60]

    def _detect_skill(self, item: Dict) -> str:
        body = item.get("body", "").lower()
        if any(w in body for w in ("invoice", "payment", "money", "transfer")):
            return "Data_Analysis_Skill"
        if any(w in body for w in ("meet", "schedule", "call", "zoom")):
            return "Task_Prioritization_Skill"
        return "Client_Communication_Skill"

    @staticmethod
    def _detect_priority(item: Dict) -> str:
        body = item.get("body", "").lower()
        if any(w in body for w in ("urgent", "asap", "emergency", "now")):
            return "high"
        return "medium"

    def shutdown(self) -> None:
        self._stop_webhook_server()
        super().shutdown()


# ------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------

def main():
    import argparse
    from dotenv import load_dotenv

    load_dotenv()

    parser = argparse.ArgumentParser(description="AI Employee WhatsApp Watcher (Silver Tier)")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--interval", type=int, default=60)
    parser.add_argument("--webhook", action="store_true", help="Enable webhook listener mode")
    parser.add_argument("--port", type=int, default=5001, help="Webhook port (default: 5001)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()
    if not vault_path.exists():
        print(f"Error: Vault path does not exist: {vault_path}")
        return 1

    mode = "webhook" if args.webhook else "file-drop"
    print(f"WhatsApp Watcher starting (mode: {mode})")
    print(f"Vault: {vault_path}")
    if not args.webhook:
        print(f"Drop WhatsApp .txt exports into: {vault_path / 'Inbox' / 'whatsapp'}")
    else:
        print(f"Webhook listening on port {args.port}")
    print("Press Ctrl+C to stop\n")

    watcher = WhatsAppWatcher(
        vault_path=str(vault_path),
        check_interval=args.interval,
        webhook_mode=args.webhook,
        webhook_port=args.port,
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
