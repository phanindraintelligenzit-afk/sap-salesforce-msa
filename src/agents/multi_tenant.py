"""
SSMSA Multi-Tenant Manager — MSP mode for managing multiple clients.

Provides tenant isolation, per-client configuration, cross-tenant analytics,
and unified MSP dashboard capabilities.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

logger = logging.getLogger("ssmsa.multitenant")


class MultiTenantManager:
    """Multi-tenant MSP mode manager."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._tenants: Dict[str, Dict[str, Any]] = {}
        self._loaded = False

    def register_tenant(
        self,
        tenant_id: str,
        name: str,
        tier: str = "standard",
        sap_config: Optional[Dict[str, Any]] = None,
        salesforce_config: Optional[Dict[str, Any]] = None,
        sla_overrides: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Register a new tenant/client in the MSP."""
        tenant = {
            "id": tenant_id,
            "name": name,
            "tier": tier,
            "is_active": True,
            "sap_config": sap_config or {},
            "salesforce_config": salesforce_config or {},
            "sla_overrides": sla_overrides or {},
            "registered_at": datetime.now(timezone.utc).isoformat(),
            "stats": {
                "total_tickets": 0,
                "open_tickets": 0,
                "resolved_tickets": 0,
                "active_alerts": 0,
                "sla_compliance_rate": 100.0,
            },
        }
        self._tenants[tenant_id] = tenant
        logger.info(f"Registered tenant: {name} ({tenant_id}, tier={tier})")
        return tenant

    def get_tenant(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        """Get tenant configuration."""
        return self._tenants.get(tenant_id)

    def get_all_tenants(self) -> List[Dict[str, Any]]:
        """Get all registered tenants."""
        return list(self._tenants.values())

    def get_active_tenants(self) -> List[Dict[str, Any]]:
        """Get active tenants only."""
        return [t for t in self._tenants.values() if t.get("is_active", True)]

    def deactivate_tenant(self, tenant_id: str) -> bool:
        """Deactivate a tenant."""
        tenant = self._tenants.get(tenant_id)
        if tenant:
            tenant["is_active"] = False
            logger.info(f"Deactivated tenant: {tenant_id}")
            return True
        return False

    def update_tenant_stats(self, tenant_id: str, stats_update: Dict[str, Any]):
        """Update tenant dashboard statistics."""
        tenant = self._tenants.get(tenant_id)
        if tenant:
            tenant["stats"].update(stats_update)

    def get_msp_dashboard(self) -> Dict[str, Any]:
        """Get consolidated MSP dashboard across all tenants."""
        active = self.get_active_tenants()
        total = len(active)
        if total == 0:
            return {
                "total_tenants": 0,
                "active_tenants": 0,
                "total_tickets": 0,
                "open_tickets": 0,
                "avg_sla_compliance": 100.0,
                "tenants": [],
            }

        total_tickets = sum(t["stats"]["total_tickets"] for t in active)
        open_tickets = sum(t["stats"]["open_tickets"] for t in active)
        avg_sla = sum(t["stats"]["sla_compliance_rate"] for t in active) / total

        return {
            "total_tenants": len(self._tenants),
            "active_tenants": total,
            "total_tickets": total_tickets,
            "open_tickets": open_tickets,
            "avg_sla_compliance": round(avg_sla, 1),
            "tenants_by_tier": {
                "standard": len([t for t in active if t["tier"] == "standard"]),
                "premium": len([t for t in active if t["tier"] == "premium"]),
                "enterprise": len([t for t in active if t["tier"] == "enterprise"]),
            },
            "tenants": [
                {
                    "id": t["id"],
                    "name": t["name"],
                    "tier": t["tier"],
                    "stats": t["stats"],
                }
                for t in active
            ],
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    def get_tenant_names(self) -> Dict[str, str]:
        """Get a simple mapping of tenant IDs to names."""
        return {tid: t["name"] for tid, t in self._tenants.items()}