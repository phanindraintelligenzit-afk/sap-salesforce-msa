"""
SSMSA Notifier — Multi-channel notification dispatcher.

Sends alerts, messages, and approval requests via Slack, Email, and Webhooks.
"""

import asyncio
import logging
from typing import Dict, Any, Optional
from datetime import datetime, timezone

logger = logging.getLogger("ssmsa.integrations.notifier")


class Notifier:
    """Multi-channel notification dispatcher."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.slack_client = None
        self._initialized = False

    async def initialize(self):
        """Initialize notification channels."""
        notifications_cfg = self.config.get("notifications", {})
        channels = notifications_cfg.get("channels", [])

        for channel in channels:
            if channel["type"] == "slack" and channel.get("enabled", True):
                try:
                    from src.integrations.slack_client import SlackClient
                    self.slack_client = SlackClient(self.config)
                    await self.slack_client.initialize()
                    logger.info("Slack notifier initialized")
                except Exception as e:
                    logger.warning(f"Slack initialization failed: {e}")

        self._initialized = True
        logger.info("Notifier initialized")

    async def send_alert(
        self,
        title: str,
        message: str,
        severity: str = "info",
        channel: Optional[str] = None,
    ):
        """Send an alert notification."""
        logger.info(f"[ALERT] [{severity.upper()}] {title}: {message[:100]}...")

        if self.slack_client:
            emoji = {
                "critical": "🔴",
                "warning": "🟡",
                "info": "🔵",
            }.get(severity, "🔵")

            await self.slack_client.send_message(
                channel=channel or "sap-integration-alerts",
                message=f"{emoji} *[{severity.upper()}] {title}*\n{message}",
            )

    async def send_message(self, channel: str, message: str):
        """Send a message to a specific channel."""
        logger.info(f"[MSG] {channel}: {message[:100]}...")

        if self.slack_client:
            await self.slack_client.send_message(channel=channel, message=message)

    async def send_approval_request(
        self,
        title: str,
        message: str,
        timeout_minutes: int = 10,
    ):
        """Send an approval request for playbook execution."""
        logger.info(f"[APPROVAL] {title}: {message[:100]}...")

        if self.slack_client:
            await self.slack_client.send_message(
                channel="sap-integration-approvals",
                message=f"⚠️ *Approval Required: {title}*\n{message}\n"
                        f"⏱ *Timeout:* {timeout_minutes} minutes",
            )

    async def close(self):
        """Clean up resources."""
        if self.slack_client:
            await self.slack_client.close()
        logger.info("Notifier closed")