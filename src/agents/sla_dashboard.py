"""
SSMSA SLA Dashboard — Real-time SLA tracking, alerting, and reporting.

Tracks service-level agreement compliance per client, severity, and integration type.
Provides metrics for Prometheus scraping and dashboard rendering.
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional
from collections import defaultdict

logger = logging.getLogger("ssmsa.sla")


class SLADashboard:
    """Real-time SLA tracking and compliance reporting."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.sla_configs: Dict[str, Dict[str, Any]] = {}
        self._load_defaults()

    def _load_defaults(self):
        """Load SLA defaults from config."""
        sla_cfg = self.config.get("slas", {})
        self.sla_configs["default"] = {
            "P1": {
                "response_time_minutes": sla_cfg.get("p1", {}).get("response_time_minutes", 15),
                "resolution_time_minutes": sla_cfg.get("p1", {}).get("resolution_time_minutes", 120),
            },
            "P2": {
                "response_time_minutes": sla_cfg.get("p2", {}).get("response_time_minutes", 30),
                "resolution_time_minutes": sla_cfg.get("p2", {}).get("resolution_time_minutes", 480),
            },
            "P3": {
                "response_time_minutes": sla_cfg.get("p3", {}).get("response_time_minutes", 60),
                "resolution_time_minutes": sla_cfg.get("p3", {}).get("resolution_time_minutes", 1440),
            },
        }

    def register_client_sla(self, client_id: str, sla_config: Dict[str, Any]):
        """Register custom SLA thresholds for a client."""
        self.sla_configs[client_id] = sla_config
        logger.info(f"Registered SLA config for client: {client_id}")

    def get_sla_config(self, client_id: str = "default") -> Dict[str, Any]:
        """Get SLA thresholds for a client (falls back to default)."""
        return self.sla_configs.get(client_id, self.sla_configs["default"])

    def check_response_sla(
        self,
        severity: str,
        ticket_created_at: datetime,
        response_at: Optional[datetime] = None,
        client_id: str = "default",
    ) -> Dict[str, Any]:
        """Check if response time meets SLA."""
        config = self.get_sla_config(client_id)
        severity_config = config.get(severity, config.get("P3"))
        threshold_minutes = severity_config["response_time_minutes"]

        now = response_at or datetime.now(timezone.utc)
        elapsed_minutes = (now - ticket_created_at).total_seconds() / 60.0

        is_compliant = elapsed_minutes <= threshold_minutes
        remaining_minutes = max(0, threshold_minutes - elapsed_minutes)

        return {
            "severity": severity,
            "threshold_minutes": threshold_minutes,
            "elapsed_minutes": round(elapsed_minutes, 1),
            "remaining_minutes": round(remaining_minutes, 1),
            "is_compliant": is_compliant,
            "breach": not is_compliant,
            "breach_by_minutes": round(abs(elapsed_minutes - threshold_minutes), 1) if not is_compliant else 0,
        }

    def check_resolution_sla(
        self,
        severity: str,
        ticket_created_at: datetime,
        resolved_at: Optional[datetime] = None,
        client_id: str = "default",
    ) -> Dict[str, Any]:
        """Check if resolution time meets SLA."""
        config = self.get_sla_config(client_id)
        severity_config = config.get(severity, config.get("P3"))
        threshold_minutes = severity_config["resolution_time_minutes"]

        now = resolved_at or datetime.now(timezone.utc)
        elapsed_minutes = (now - ticket_created_at).total_seconds() / 60.0

        is_compliant = elapsed_minutes <= threshold_minutes

        return {
            "severity": severity,
            "threshold_minutes": threshold_minutes,
            "elapsed_minutes": round(elapsed_minutes, 1),
            "is_compliant": is_compliant,
            "breach": not is_compliant,
            "breach_by_minutes": round(abs(elapsed_minutes - threshold_minutes), 1) if not is_compliant else 0,
        }

    def get_dashboard_metrics(self, tickets: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate aggregate SLA metrics for dashboard display."""
        total = len(tickets)
        if total == 0:
            return {
                "total_tickets": 0,
                "compliant": 0,
                "breached": 0,
                "compliance_rate": 100.0,
                "by_severity": {},
            }

        by_severity = defaultdict(lambda: {"total": 0, "compliant": 0, "breached": 0})
        for t in tickets:
            sev = t.get("severity", "P3")
            sla_check = self.check_response_sla(
                severity=sev,
                ticket_created_at=t.get("created_at", datetime.now(timezone.utc)),
                client_id=t.get("client_id", "default"),
            )
            by_severity[sev]["total"] += 1
            if sla_check["is_compliant"]:
                by_severity[sev]["compliant"] += 1
            else:
                by_severity[sev]["breached"] += 1

        total_compliant = sum(s["compliant"] for s in by_severity.values())
        total_breached = sum(s["breached"] for s in by_severity.values())

        return {
            "total_tickets": total,
            "compliant": total_compliant,
            "breached": total_breached,
            "compliance_rate": round((total_compliant / total) * 100, 1) if total > 0 else 100.0,
            "by_severity": dict(by_severity),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    def get_breach_alerts(self, tickets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Get active SLA breach alerts for monitoring."""
        alerts = []
        for t in tickets:
            for check_type in ["response", "resolution"]:
                if check_type == "response":
                    sla_check = self.check_response_sla(
                        severity=t.get("severity", "P3"),
                        ticket_created_at=t.get("created_at", datetime.now(timezone.utc)),
                        client_id=t.get("client_id", "default"),
                    )
                else:
                    sla_check = self.check_resolution_sla(
                        severity=t.get("severity", "P3"),
                        ticket_created_at=t.get("created_at", datetime.now(timezone.utc)),
                        client_id=t.get("client_id", "default"),
                    )

                if sla_check["breach"]:
                    alerts.append({
                        "ticket_id": t.get("id", "unknown"),
                        "client_id": t.get("client_id", "default"),
                        "severity": t.get("severity", "P3"),
                        "check_type": check_type,
                        "breach_by_minutes": sla_check["breach_by_minutes"],
                        "threshold_minutes": sla_check["threshold_minutes"],
                        "elapsed_minutes": sla_check["elapsed_minutes"],
                        "alerted_at": datetime.now(timezone.utc).isoformat(),
                    })
        return alerts