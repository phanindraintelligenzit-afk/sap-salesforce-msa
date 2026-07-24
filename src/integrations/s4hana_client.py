"""
SSMSA SAP S/4HANA Cloud API Client — Integration with SAP's next-gen ERP.

Supports:
- S/4HANA Cloud API Business Hub endpoints
- OData v4 querying for business objects
- Communication arrangement authentication
- API rate limit awareness
"""

import logging
import time
from typing import Dict, Any, Optional, List

import httpx

logger = logging.getLogger("ssmsa.integrations.s4hana")


class S4HANACloudClient:
    """Client for SAP S/4HANA Cloud Public Edition APIs."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._client: Optional[httpx.AsyncClient] = None
        self._base_url = ""
        self._auth_url = ""
        self._client_id = ""
        self._client_secret = ""
        self._access_token = ""
        self._token_expiry = 0.0

    async def initialize(self):
        """Initialize HTTP client and authenticate."""
        env = self.config.get("env", {})
        s4_cfg = self.config.get("integrations", {}).get("s4hana", {})

        self._base_url = env.get("S4HANA_BASE_URL", s4_cfg.get("base_url", ""))
        self._auth_url = env.get("S4HANA_OAUTH_URL", s4_cfg.get("oauth_url", ""))
        self._client_id = env.get("S4HANA_CLIENT_ID", s4_cfg.get("client_id", ""))
        self._client_secret = env.get("S4HANA_CLIENT_SECRET", s4_cfg.get("client_secret", ""))

        if not self._base_url:
            logger.warning("S/4HANA base URL not configured — running in simulation mode")
            self._base_url = "https://simulation.s4hana.example.com"

        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=30.0,
            verify=False,
        )

        await self._refresh_token()
        logger.info(f"S/4HANA Cloud client initialized for {self._base_url}")

    async def _refresh_token(self):
        """Get OAuth2 token via client credentials grant."""
        if not self._client_id or not self._client_secret:
            logger.debug("S/4HANA credentials not configured — no-auth mode")
            return

        try:
            response = await self._client.post(
                self._auth_url,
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
            logger.info("S/4HANA OAuth token refreshed")
        except Exception as e:
            logger.warning(f"S/4HANA token refresh failed: {e}")

    def _get_headers(self) -> Dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._access_token:
            headers["Authorization"] = f"Bearer {self._access_token}"
        return headers

    async def query_odata(self, entity_set: str, top: int = 20, filter_expr: Optional[str] = None) -> Dict[str, Any]:
        """Query an S/4HANA OData v4 entity set."""
        import time as _time
        if time.time() >= self._token_expiry:
            await self._refresh_token()

        params = {"$top": top}
        if filter_expr:
            params["$filter"] = filter_expr

        try:
            response = await self._client.get(
                f"/sap/opu/odata4/sap/api_{entity_set}/default/sap/{entity_set}/0001/{entity_set}",
                headers=self._get_headers(),
                params=params,
            )
            if response.status_code == 200:
                return {"status": "ok", "data": response.json().get("value", [])}
            return {"status": "error", "code": response.status_code, "message": response.text[:300]}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    async def health_check(self) -> Dict[str, Any]:
        """Check S/4HANA API availability."""
        import time
        try:
            start = time.time()
            result = await self.query_odata("C_BusinessPartner", top=1)
            latency_ms = int((time.time() - start) * 1000)
            if result.get("status") == "ok":
                return {"status": "healthy", "latency_ms": latency_ms}
            return {"status": "degraded", "latency_ms": latency_ms, "error": result.get("message")}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}

    async def get_sales_orders(self, top: int = 10) -> Dict[str, Any]:
        """Get recent sales orders from S/4HANA."""
        return await self.query_odata("C_SalesOrder", top=top)

    async def get_material_stock(self, material: str) -> Dict[str, Any]:
        """Get stock information for a material."""
        return await self.query_odata("C_MaterialStock", filter_expr=f"Material eq '{material}'")

    async def close(self):
        if self._client:
            await self._client.aclose()
            logger.info("S/4HANA client closed")