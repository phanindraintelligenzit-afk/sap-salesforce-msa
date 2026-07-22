"""
SAP CPI (Cloud Platform Integration) REST API client.

Handles communication with SAP CPI to monitor message processing,
retrieve message logs, and resubmit failed messages.
"""

import asyncio
import logging
import time
from typing import Dict, Any, Optional

import httpx

logger = logging.getLogger("ssmsa.integrations.sap_cpi")


class SAPCPIClient:
    """Client for SAP Cloud Platform Integration REST API."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._client: Optional[httpx.AsyncClient] = None
        self._base_url = ""
        self._token_url = ""
        self._client_id = ""
        self._client_secret = ""
        self._access_token = ""
        self._token_expiry = 0

    async def initialize(self):
        """Initialize HTTP client and get OAuth token."""
        env = self.config.get("env", {})

        self._base_url = env.get("SAP_CPI_BASE_URL", "")
        self._token_url = env.get("SAP_CPI_OAUTH_TOKEN_URL", "")
        self._client_id = env.get("SAP_CPI_CLIENT_ID", "")
        self._client_secret = env.get("SAP_CPI_CLIENT_SECRET", "")

        if not self._base_url:
            logger.warning("SAP CPI base URL not configured — running in simulation mode")
            self._base_url = "https://simulation.cpi.example.com"

        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=30.0,
            verify=False,  # In production, use proper SSL verification
        )

        await self._refresh_token()
        logger.info(f"SAP CPI client initialized for {self._base_url}")

    async def _refresh_token(self):
        """Refresh OAuth2 token for CPI API."""
        if not self._client_id or not self._client_secret:
            logger.debug("CPI credentials not configured — using no-auth mode")
            return

        try:
            response = await self._client.post(
                self._token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            response.raise_for_status()
            token_data = response.json()
            self._access_token = token_data.get("access_token", "")
            self._token_expiry = time.time() + token_data.get("expires_in", 3600) - 60
            logger.info("CPI OAuth token refreshed successfully")

        except Exception as e:
            logger.warning(f"CPI token refresh failed (will retry): {e}")
            self._access_token = ""
            self._token_expiry = 0

    async def _ensure_token(self):
        """Ensure we have a valid token."""
        if time.time() >= self._token_expiry:
            await self._refresh_token()

    def _get_headers(self) -> Dict[str, str]:
        """Get auth headers for CPI API."""
        headers = {"Accept": "application/json"}
        if self._access_token:
            headers["Authorization"] = f"Bearer {self._access_token}"
        return headers

    async def health_check(self) -> Dict[str, Any]:
        """Check CPI health and get message processing status."""
        await self._ensure_token()

        try:
            # In production, hit the CPI monitoring endpoint
            # GET /api/v1/monitoring/message-processing-logs
            response = await self._client.get(
                "/api/v1/monitoring/message-processing-logs",
                headers=self._get_headers(),
                params={"$top": 10, "$orderby": "ModifiedAt desc"},
            )

            if response.status_code == 200:
                data = response.json()
                logs = data.get("d", {}).get("results", [])
                failed = [l for l in logs if l.get("Status") == "FAILED"]

                return {
                    "status": "healthy",
                    "message_count": len(logs),
                    "failed_messages": len(failed),
                    "recent_errors": [l.get("LogMessage", "")[:200] for l in failed[:5]],
                }
            else:
                return {
                    "status": "degraded",
                    "error": f"CPI API returned {response.status_code}: {response.text[:200]}",
                }

        except httpx.RequestError as e:
            return {
                "status": "unhealthy",
                "error": f"CPI connection failed: {e}",
            }

    async def get_message_log(self, message_id: str) -> Dict[str, Any]:
        """Get details of a specific message processing log."""
        await self._ensure_token()

        try:
            response = await self._client.get(
                f"/api/v1/monitoring/message-processing-logs('{message_id}')",
                headers=self._get_headers(),
            )

            if response.status_code == 200:
                return response.json()
            return {"error": f"Message log not found: {response.status_code}"}

        except Exception as e:
            return {"error": str(e)}

    async def resubmit_message(self, message_id: str) -> Dict[str, Any]:
        """Resubmit a failed message for reprocessing."""
        await self._ensure_token()

        try:
            response = await self._client.post(
                f"/api/v1/monitoring/message-processing-logs('{message_id}')/resubmit",
                headers=self._get_headers(),
            )

            if response.status_code in (200, 202):
                return {"status": "resubmitted", "message_id": message_id}
            return {"error": f"Resubmit failed: {response.status_code}"}

        except Exception as e:
            return {"error": str(e)}

    async def close(self):
        """Close the HTTP client."""
        if self._client:
            await self._client.aclose()
            logger.info("SAP CPI client closed")