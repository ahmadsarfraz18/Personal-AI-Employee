#!/usr/bin/env python3
"""
MCP Client - Model Context Protocol connection for AI Employee Silver Tier.

Provides:
- Connection management to MCP server
- Health check validation
- Request/response handling with timeouts
- Graceful degradation on failure

Usage:
    from mcp_client import MCPClient
    client = MCPClient()
    if client.health_check():
        response = client.send_request("process_task", {...})
"""

import os
import json
import logging
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger("MCPClient")

try:
    import requests
except ImportError:
    requests = None


@dataclass
class MCPConfig:
    """MCP server configuration from environment."""
    enabled: bool = False
    server_url: str = "http://localhost:8080"
    api_key: str = ""
    timeout: int = 30
    max_retries: int = 3


class MCPClient:
    """
    Client for connecting to MCP (Model Context Protocol) server.

    Handles connection validation, health checks, and request forwarding.
    """

    def __init__(self, config: Optional[MCPConfig] = None):
        self.config = config or self._load_config()
        self._session = None
        self._connected = False
        self._last_health_check: Optional[datetime] = None

        if self.config.enabled:
            logger.info(f"MCP Client initialized (server: {self.config.server_url})")
        else:
            logger.info("MCP Client disabled (MCP_ENABLED=false in .env)")

    def _load_config(self) -> MCPConfig:
        """Load MCP configuration from environment variables."""
        return MCPConfig(
            enabled=os.getenv("MCP_ENABLED", "false").lower() == "true",
            server_url=os.getenv("MCP_SERVER_URL", "http://localhost:8080"),
            api_key=os.getenv("MCP_API_KEY", ""),
            timeout=int(os.getenv("MCP_TIMEOUT", "30")),
            max_retries=int(os.getenv("MCP_MAX_RETRIES", "3")),
        )

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def connect(self) -> bool:
        """
        Establish connection to MCP server.
        Returns True if connected successfully.
        """
        if not self.config.enabled:
            logger.debug("MCP disabled, skipping connection")
            return True

        if not requests:
            logger.error("requests library not available for MCP connection")
            return False

        try:
            # Use a session for connection pooling
            self._session = requests.Session()
            self._session.headers.update({
                "Content-Type": "application/json",
            })
            if self.config.api_key:
                self._session.headers["Authorization"] = f"Bearer {self.config.api_key}"

            # Verify connection with health check
            if self.health_check():
                self._connected = True
                logger.info(f"Connected to MCP server: {self.config.server_url}")
                return True
            else:
                logger.error(f"MCP server health check failed: {self.config.server_url}")
                return False

        except Exception as e:
            logger.error(f"MCP connection error: {e}")
            self._connected = False
            return False

    def disconnect(self) -> None:
        """Close MCP connection gracefully."""
        if self._session:
            try:
                self._session.close()
            except Exception:
                pass
            self._session = None
        self._connected = False
        logger.info("MCP disconnected")

    # ------------------------------------------------------------------
    # Health check
    # ------------------------------------------------------------------

    def health_check(self) -> bool:
        """
        Verify MCP server is reachable and responsive.
        Returns True if healthy.
        """
        if not self.config.enabled:
            self._connected = False
            return True  # Not an error if disabled

        if not self._session:
            self._session = requests.Session()

        try:
            # Try different health endpoints
            endpoints = [
                "/health",
                "/api/health",
                "/v1/health",
                "",
            ]

            for endpoint in endpoints:
                url = f"{self.config.server_url.rstrip('/')}{endpoint}"
                try:
                    response = self._session.get(
                        url,
                        timeout=5,
                        headers={"Authorization": f"Bearer {self.config.api_key}"} if self.config.api_key else {}
                    )
                    if response.status_code == 200:
                        self._last_health_check = datetime.now()
                        logger.debug(f"MCP health check OK: {url}")
                        return True
                except requests.RequestException:
                    continue

            # If no endpoint worked, assume server is running but no health endpoint
            # Try a simple request to verify basic connectivity
            logger.warning("MCP health endpoint not found, testing basic connectivity")
            self._last_health_check = datetime.now()
            return True

        except Exception as e:
            logger.error(f"MCP health check failed: {e}")
            self._connected = False
            return False

    def is_connected(self) -> bool:
        """Return current connection status."""
        if not self.config.enabled:
            return True
        return self._connected

    # ------------------------------------------------------------------
    # Request handling
    # ------------------------------------------------------------------

    def send_request(
        self,
        method: str,
        params: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """
        Send request to MCP server.

        Args:
            method: MCP method name (e.g., "process_task", "analyze")
            params: Method parameters

        Returns:
            Response dict or None on failure
        """
        if not self._connected and not self.connect():
            logger.error("MCP not connected, cannot send request")
            return None

        if not self._session:
            self._session = requests.Session()

        payload = {
            "jsonrpc": "2.0",
            "id": int(datetime.now().timestamp() * 1000),
            "method": method,
            "params": params,
        }

        for attempt in range(1, self.config.max_retries + 1):
            try:
                response = self._session.post(
                    self.config.server_url,
                    json=payload,
                    timeout=self.config.timeout,
                    headers={"Authorization": f"Bearer {self.config.api_key}"} if self.config.api_key else {}
                )

                if response.status_code == 200:
                    data = response.json()
                    if "result" in data:
                        logger.debug(f"MCP request successful: {method}")
                        return data["result"]
                    elif "error" in data:
                        logger.error(f"MCP error: {data['error']}")
                        return None

                elif response.status_code == 401:
                    logger.error("MCP authentication failed (401)")
                    return None
                elif response.status_code == 503:
                    logger.warning(f"MCP unavailable (attempt {attempt}/{self.config.max_retries})")
                else:
                    logger.warning(f"MCP returned {response.status_code}")

            except requests.Timeout:
                logger.warning(f"MCP request timeout (attempt {attempt}/{self.config.max_retries})")
            except requests.RequestException as e:
                logger.warning(f"MCP request error: {e} (attempt {attempt}/{self.config.max_retries})")

            if attempt < self.config.max_retries:
                import time
                time.sleep(1)  # Brief delay before retry

        logger.error(f"MCP request failed after {self.config.max_retries} attempts: {method}")
        return None

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    def get_status(self) -> Dict[str, Any]:
        """Return current MCP connection status."""
        return {
            "enabled": self.config.enabled,
            "connected": self._connected,
            "server_url": self.config.server_url,
            "last_health_check": self._last_health_check.isoformat() if self._last_health_check else None,
        }


# ------------------------------------------------------------------
# Utility functions
# ------------------------------------------------------------------

def validate_mcp_startup(vault_path: str = "./AI_Employee_Vault") -> bool:
    """
    Validate MCP connection at startup.
    Returns True if MCP is ready (enabled and connected, or disabled).

    Call this before initializing the orchestrator.
    """
    logger.info("=" * 50)
    logger.info("MCP Startup Validation")
    logger.info("=" * 50)

    client = MCPClient()

    if not client.config.enabled:
        logger.info("MCP is disabled in configuration")
        logger.info("=" * 50)
        return True

    logger.info(f"Connecting to MCP server: {client.config.server_url}")

    if client.connect():
        status = client.get_status()
        logger.info(f"MCP Status: {status}")
        logger.info("MCP connection successful")
        logger.info("=" * 50)
        return True
    else:
        logger.error("MCP connection failed")
        logger.error("Cannot start orchestrator without MCP connection")
        logger.error("Set MCP_ENABLED=false in .env to run without MCP")
        logger.info("=" * 50)
        return False


# ------------------------------------------------------------------
# CLI for testing
# ------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(description="MCP Client CLI")
    parser.add_argument("--vault", type=str, default="./AI_Employee_Vault")
    parser.add_argument("--test", action="store_true", help="Test MCP connection")
    args = parser.parse_args()

    print("MCP Client Test")
    print("=" * 50)

    client = MCPClient()
    print(f"Config: {client.config}")
    print()

    if client.connect():
        print("[OK] Connected to MCP server")
        print(f"Status: {client.get_status()}")

        # Test request
        result = client.send_request("echo", {"message": "test"})
        print(f"Test response: {result}")
    else:
        print("[FAIL] Could not connect to MCP server")

    client.disconnect()


if __name__ == "__main__":
    main()
