"""
Slack client for SSMSA notifications.

Handles sending messages, alerts, and approval requests to Slack channels.
"""

import asyncio
import logging
from typing import Dict, Any, Optional

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

logger = logging.getLogger("ssmsa.integrations.slack")


class SlackClient:
    """Slack Web API client for notifications."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._client: Optional[WebClient] = None
        self._initialized = False

    async def initialize(self):
        """Initialize Slack client."""
        env = self.config.get("env", {})
        bot_token = env.get("SLACK_BOT_TOKEN", "")

        if not bot_token:
            logger.warning("Slack bot token not configured — running in simulation mode")
            self._initialized = True
            return

        try:
            self._client = WebClient(token=bot_token)
            # Test auth
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(None, self._client.auth_test)
            logger.info(f"Slack client initialized — bot: {response.get('user')}")
            self._initialized = True

        except SlackApiError as e:
            logger.error(f"Slack authentication failed: {e}")
            self._initialized = True  # Allow simulation mode

    async def send_message(self, channel: str, message: str):
        """Send a message to a Slack channel."""
        # Use channel name without # prefix
        channel = channel.lstrip("#")

        if self._client:
            try:
                loop = asyncio.get_event_loop()
                response = await loop.run_in_executor(
                    None,
                    lambda: self._client.chat_postMessage(
                        channel=channel,
                        text=message,
                        unfurl_links=False,
                        unfurl_media=False,
                    ),
                )
                logger.info(f"Slack message sent to #{channel} (ts: {response.get('ts')})")
                return response

            except SlackApiError as e:
                logger.error(f"Slack API error: {e.response['error']}")
                return None
        else:
            logger.info(f"[SIMULATED] Slack message to #{channel}: {message[:100]}...")
            return {"ok": True, "simulated": True}

    async def send_block_message(
        self,
        channel: str,
        blocks: list,
        text: str = "",
    ):
        """Send a message with Slack Block Kit blocks."""
        channel = channel.lstrip("#")

        if self._client:
            try:
                loop = asyncio.get_event_loop()
                response = await loop.run_in_executor(
                    None,
                    lambda: self._client.chat_postMessage(
                        channel=channel,
                        blocks=blocks,
                        text=text or "Message from SSMSA",
                    ),
                )
                return response
            except SlackApiError as e:
                logger.error(f"Slack block message error: {e.response['error']}")
                return None
        else:
            logger.info(f"[SIMULATED] Slack block message to #{channel}")
            return {"ok": True, "simulated": True}

    async def close(self):
        """Clean up Slack client."""
        if self._client:
            logger.info("Slack client closed")
        self._client = None
        self._initialized = False