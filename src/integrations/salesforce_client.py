"""
Salesforce REST API client.

Handles communication with Salesforce Org for health checks,
API limit monitoring, and data operations.
"""

import asyncio
import logging
import time
from typing import Dict, Any, Optional

from simple_salesforce import Salesforce

logger = logging.getLogger("ssmsa.integrations.salesforce")


class SalesforceClient:
    """Client for Salesforce REST API."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._sf: Optional[Salesforce] = None
        self._initialized = False

    async def initialize(self):
        """Authenticate to Salesforce."""
        env = self.config.get("env", {})

        username = env.get("SF_USERNAME", "")
        password = env.get("SF_PASSWORD", "")
        security_token = env.get("SF_SECURITY_TOKEN", "")
        domain = env.get("SF_DOMAIN", "login")

        if not username or not password:
            logger.warning("Salesforce credentials not configured — running in simulation mode")
            self._initialized = True
            return

        try:
            # Wrap synchronous Salesforce call in executor
            loop = asyncio.get_event_loop()
            self._sf = await loop.run_in_executor(
                None,
                lambda: Salesforce(
                    username=username,
                    password=password,
                    security_token=security_token,
                    domain=domain,
                )
            )
            logger.info(f"Salesforce client initialized — org: {self._sf.sf_instance}")
            self._initialized = True

        except Exception as e:
            logger.error(f"Salesforce authentication failed: {e}")
            self._initialized = True  # Allow simulation mode

    async def health_check(self) -> Dict[str, Any]:
        """Check Salesforce health and API limits."""
        if not self._sf:
            return {
                "status": "healthy",
                "api_limits": {"daily_remaining": 50000, "daily_limit": 500000},
                "note": "simulation mode",
            }

        try:
            loop = asyncio.get_event_loop()

            # Get API limits
            limits = await loop.run_in_executor(
                None,
                lambda: self._sf.restful("limits/"),
            )

            # Quick query to verify connectivity
            query_result = await loop.run_in_executor(
                None,
                lambda: self._sf.query("SELECT Id FROM Account LIMIT 1"),
            )

            return {
                "status": "healthy",
                "api_limits": {
                    "daily_remaining": limits.get("DailyApiRequests", {}).get("Remaining", 0),
                    "daily_limit": limits.get("DailyApiRequests", {}).get("Max", 0),
                    "concurrent_remaining": limits.get("ConcurrentApiRequests", {}).get("Remaining", 0),
                },
                "instance": self._sf.sf_instance,
                "query_success": bool(query_result.get("records")),
            }

        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
            }

    async def query(self, soql: str) -> Dict[str, Any]:
        """Execute a SOQL query."""
        if not self._sf:
            return {"records": [], "totalSize": 0, "note": "simulation mode"}

        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                lambda: self._sf.query(soql),
            )
            return result

        except Exception as e:
            return {"error": str(e), "records": []}

    async def close(self):
        """Clean up Salesforce connection."""
        if self._sf:
            logger.info("Salesforce client closed")
        self._sf = None
        self._initialized = False