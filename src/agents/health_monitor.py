"""
SSMSA Health Monitor — Integration health monitoring and alerting.

Periodically polls SAP CPI and Salesforce APIs to detect
integration failures, latency spikes, and connectivity issues.
"""

import asyncio
import logging
import time
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional

from src.integrations.sap_cpi_client import SAPCPIClient
from src.integrations.salesforce_client import SalesforceClient
from src.integrations.notifier import Notifier

logger = logging.getLogger("ssmsa.agents.monitor")


class HealthMonitor:
    """Integration health monitoring agent."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.sap_cpi_client: Optional[SAPCPIClient] = None
        self.salesforce_client: Optional[SalesforceClient] = None
        self.notifier: Optional[Notifier] = None
        self._running = False
        self._failure_counts: Dict[str, int] = {}
        self._last_alert_time: Dict[str, datetime] = {}

    async def initialize(self):
        """Initialize API clients and notifier."""
        monitor_cfg = self.config.get("monitoring", {})

        # Initialize SAP CPI client
        if monitor_cfg.get("sap_cpi", {}).get("enabled", True):
            self.sap_cpi_client = SAPCPIClient(self.config)
            await self.sap_cpi_client.initialize()
            logger.info("SAP CPI client initialized")

        # Initialize Salesforce client
        if monitor_cfg.get("salesforce", {}).get("enabled", True):
            self.salesforce_client = SalesforceClient(self.config)
            await self.salesforce_client.initialize()
            logger.info("Salesforce client initialized")

        # Initialize notifier
        self.notifier = Notifier(self.config)
        await self.notifier.initialize()
        logger.info("Notifier initialized")

        logger.info("Health monitor initialized successfully")

    async def check_sap_cpi(self) -> Dict[str, Any]:
        """Check SAP CPI health."""
        if not self.sap_cpi_client:
            return {"service": "sap_cpi", "status": "disabled", "latency_ms": None}

        result = {
            "service": "sap_cpi",
            "status": "unknown",
            "latency_ms": None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        try:
            start = time.time()
            # Check CPI message processing status
            health = await self.sap_cpi_client.health_check()
            latency = int((time.time() - start) * 1000)

            result["latency_ms"] = latency
            if health.get("status") == "healthy":
                result["status"] = "healthy"
                result["message_count"] = health.get("message_count", 0)
                result["failed_messages"] = health.get("failed_messages", 0)
                self._failure_counts["sap_cpi"] = 0
            else:
                result["status"] = "degraded"
                result["error"] = health.get("error", "Unknown issue")
                self._increment_failure("sap_cpi", result)

        except Exception as e:
            result["status"] = "unhealthy"
            result["error"] = str(e)
            self._increment_failure("sap_cpi", result)

        return result

    async def check_salesforce(self) -> Dict[str, Any]:
        """Check Salesforce health."""
        if not self.salesforce_client:
            return {"service": "salesforce", "status": "disabled", "latency_ms": None}

        result = {
            "service": "salesforce",
            "status": "unknown",
            "latency_ms": None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        try:
            start = time.time()
            health = await self.salesforce_client.health_check()
            latency = int((time.time() - start) * 1000)

            result["latency_ms"] = latency
            if health.get("status") == "healthy":
                result["status"] = "healthy"
                result["api_limits"] = health.get("api_limits", {})
                self._failure_counts["salesforce"] = 0
            else:
                result["status"] = "degraded"
                result["error"] = health.get("error", "Unknown issue")
                self._increment_failure("salesforce", result)

        except Exception as e:
            result["status"] = "unhealthy"
            result["error"] = str(e)
            self._increment_failure("salesforce", result)

        return result

    def _increment_failure(self, service: str, result: Dict[str, Any]):
        """Track failure count and alert if threshold exceeded."""
        self._failure_counts[service] = self._failure_counts.get(service, 0) + 1
        result["failure_count"] = self._failure_counts[service]

        threshold = self.config.get("monitoring", {}).get("alert_on_failure_count", 3)
        cooldown = self.config.get("monitoring", {}).get("alert_cooldown_minutes", 15)

        if self._failure_counts[service] >= threshold:
            last_alert = self._last_alert_time.get(service)
            now = datetime.now(timezone.utc)
            if not last_alert or (now - last_alert) > timedelta(minutes=cooldown):
                logger.warning(
                    f"Alert threshold reached for {service}: "
                    f"{self._failure_counts[service]} consecutive failures"
                )
                self._last_alert_time[service] = now
                result["alert"] = True

    async def run_health_check(self) -> List[Dict[str, Any]]:
        """Run a single health check cycle."""
        checks = []
        sap_result = await self.check_sap_cpi()
        sf_result = await self.check_salesforce()

        checks.append(sap_result)
        checks.append(sf_result)

        # Log results
        for c in checks:
            if c["status"] != "healthy":
                logger.warning(
                    f"{c['service']}: {c['status']} "
                    f"(latency: {c.get('latency_ms', 'N/A')}ms, "
                    f"errors: {c.get('failure_count', 0)})"
                )
            else:
                logger.debug(
                    f"{c['service']}: {c['status']} "
                    f"(latency: {c.get('latency_ms', 'N/A')}ms)"
                )

        return checks

    async def run(self):
        """Main run loop — periodic health checks."""
        self._running = True
        interval = self.config.get("agent", {}).get("health_check_interval", 600)
        logger.info(f"Health monitor entering run loop (interval: {interval}s)")

        while self._running:
            try:
                results = await self.run_health_check()

                # Send notifications for alerts
                for r in results:
                    if r.get("alert"):
                        await self.notifier.send_alert(
                            title=f"Integration Health Alert: {r['service']}",
                            message=(
                                f"Service: {r['service']}\n"
                                f"Status: {r['status']}\n"
                                f"Error: {r.get('error', 'N/A')}\n"
                                f"Consecutive failures: {r.get('failure_count', 0)}"
                            ),
                            severity="critical",
                        )

                await asyncio.sleep(interval)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Health check cycle failed: {e}", exc_info=True)
                await asyncio.sleep(60)

    async def shutdown(self):
        """Clean up resources."""
        self._running = False
        logger.info("Health monitor shutting down")

        if self.sap_cpi_client:
            await self.sap_cpi_client.close()
        if self.salesforce_client:
            await self.salesforce_client.close()
        if self.notifier:
            await self.notifier.close()