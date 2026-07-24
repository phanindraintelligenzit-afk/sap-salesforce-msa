"""
SSMSA Metrics — Prometheus metrics exposition for monitoring and alerting.

Exposes agent health, ticket throughput, SLA compliance, and integration latency
as Prometheus gauge/counter/histogram metrics on a configurable HTTP endpoint.
"""

import logging
import asyncio
from typing import Dict, Any, Optional

logger = logging.getLogger("ssmsa.metrics")

try:
    from prometheus_client import start_http_server, Counter, Gauge, Histogram, generate_latest, CollectorRegistry
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False
    logger.warning("prometheus_client not available — metrics will use simulated mode")


class MetricsExporter:
    """Prometheus metrics exporter for SSMSA."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._server_started = False
        self._registry = None

        # Metric definitions
        self.tickets_classified = None
        self.tickets_auto_vs_manual = None
        self.playbook_executions = None
        self.playbook_success_rate = None
        self.health_status = None
        self.health_latency = None
        self.sla_compliance_rate = None
        self.sla_breaches = None
        self.active_tenants = None
        self.llm_request_latency = None
        self.kb_query_count = None
        self.error_count = None

    def initialize(self):
        """Initialize and register Prometheus metrics."""
        if not PROMETHEUS_AVAILABLE:
            logger.info("Metrics exporter running in simulated mode (prometheus_client not installed)")
            return

        self._registry = CollectorRegistry()

        # ── Ticket Metrics ──
        self.tickets_classified = Counter(
            "ssmsa_tickets_classified_total",
            "Total number of tickets classified",
            ["category", "severity", "client_id"],
            registry=self._registry,
        )
        self.tickets_auto_vs_manual = Counter(
            "ssmsa_tickets_auto_classified_total",
            "Tickets by auto vs manual classification",
            ["auto_classified", "client_id"],
            registry=self._registry,
        )

        # ── Playbook Metrics ──
        self.playbook_executions = Counter(
            "ssmsa_playbook_executions_total",
            "Total playbook executions by name and status",
            ["playbook_name", "status", "client_id"],
            registry=self._registry,
        )
        self.playbook_success_rate = Gauge(
            "ssmsa_playbook_success_rate",
            "Playbook success rate (0.0 - 1.0)",
            ["client_id"],
            registry=self._registry,
        )

        # ── Health Metrics ──
        self.health_status = Gauge(
            "ssmsa_integration_health_status",
            "Integration health status (1=healthy, 0=degraded, -1=unhealthy)",
            ["service", "client_id"],
            registry=self._registry,
        )
        self.health_latency = Histogram(
            "ssmsa_integration_health_latency_ms",
            "Integration health check latency in ms",
            ["service", "client_id"],
            buckets=[10, 50, 100, 250, 500, 1000, 2500, 5000, 10000],
            registry=self._registry,
        )

        # ── SLA Metrics ──
        self.sla_compliance_rate = Gauge(
            "ssmsa_sla_compliance_rate",
            "SLA compliance rate (0.0 - 100.0)",
            ["severity", "check_type", "client_id"],
            registry=self._registry,
        )
        self.sla_breaches = Counter(
            "ssmsa_sla_breaches_total",
            "Total SLA breaches",
            ["severity", "check_type", "client_id"],
            registry=self._registry,
        )

        # ── System Metrics ──
        self.active_tenants = Gauge(
            "ssmsa_active_tenants",
            "Number of active tenants/clients",
            registry=self._registry,
        )
        self.llm_request_latency = Histogram(
            "ssmsa_llm_request_latency_ms",
            "LLM request latency in ms",
            ["provider", "model"],
            buckets=[100, 250, 500, 1000, 2500, 5000, 10000, 30000],
            registry=self._registry,
        )
        self.kb_query_count = Counter(
            "ssmsa_kb_queries_total",
            "Total knowledge base queries",
            ["result_count"],
            registry=self._registry,
        )
        self.error_count = Counter(
            "ssmsa_errors_total",
            "Total errors by type",
            ["error_type", "component"],
            registry=self._registry,
        )

        logger.info("All Prometheus metrics registered")

    async def start_server(self, port: int = 8000):
        """Start the Prometheus HTTP metrics server (non-blocking via thread)."""
        if not PROMETHEUS_AVAILABLE:
            logger.info(f"[SIMULATED] Metrics server would start on port {port}")
            self._server_started = True
            return

        if self._server_started:
            return

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: start_http_server(port, registry=self._registry))
        self._server_started = True
        logger.info(f"Prometheus metrics server started on port {port}")

    def record_ticket_classified(self, category: str, severity: str, client_id: str, auto_classified: bool):
        """Record a ticket classification event."""
        if not PROMETHEUS_AVAILABLE:
            return
        self.tickets_classified.labels(category=category, severity=severity, client_id=client_id).inc()
        self.tickets_auto_vs_manual.labels(auto_classified=str(auto_classified), client_id=client_id).inc()

    def record_playbook_execution(self, playbook_name: str, status: str, client_id: str):
        """Record a playbook execution event."""
        if not PROMETHEUS_AVAILABLE:
            return
        self.playbook_executions.labels(playbook_name=playbook_name, status=status, client_id=client_id).inc()

    def record_health_status(self, service: str, client_id: str, status: str, latency_ms: int):
        """Record integration health status."""
        if not PROMETHEUS_AVAILABLE:
            return
        status_value = 1 if status == "healthy" else (0 if status == "degraded" else -1)
        self.health_status.labels(service=service, client_id=client_id).set(status_value)
        self.health_latency.labels(service=service, client_id=client_id).observe(latency_ms)

    def record_sla(self, severity: str, check_type: str, client_id: str, compliance_rate: float, breach: bool):
        """Record SLA compliance rate and breaches."""
        if not PROMETHEUS_AVAILABLE:
            return
        self.sla_compliance_rate.labels(severity=severity, check_type=check_type, client_id=client_id).set(compliance_rate)
        if breach:
            self.sla_breaches.labels(severity=severity, check_type=check_type, client_id=client_id).inc()

    def record_llm_latency(self, provider: str, model: str, latency_ms: int):
        """Record LLM request latency."""
        if not PROMETHEUS_AVAILABLE:
            return
        self.llm_request_latency.labels(provider=provider, model=model).observe(latency_ms)

    def record_error(self, error_type: str, component: str):
        """Record an error occurrence."""
        if not PROMETHEUS_AVAILABLE:
            return
        self.error_count.labels(error_type=error_type, component=component).inc()

    def set_active_tenants(self, count: int):
        """Set the active tenant count."""
        if not PROMETHEUS_AVAILABLE:
            return
        self.active_tenants.set(count)