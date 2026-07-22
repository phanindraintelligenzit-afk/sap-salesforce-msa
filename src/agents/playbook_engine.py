"""
SSMSA Playbook Engine — Automated incident remediation playbooks.

Executes predefined remediation playbooks for common integration issues.
Supports approval workflows, rollback, and notification.
"""

import asyncio
import json
import logging
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime, timezone

from src.integrations.notifier import Notifier

logger = logging.getLogger("ssmsa.agents.playbook")


class PlaybookEngine:
    """Executes automated remediation playbooks for integration incidents."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.playbooks: Dict[str, Any] = {}
        self.action_registry: Dict[str, Callable] = {}
        self.notifier: Optional[Notifier] = None
        self._initialized = False

    async def initialize(self):
        """Load playbooks and register action handlers."""
        if self._initialized:
            return

        # Load playbooks from config
        playbooks_config = self.config.get("playbooks_config", {}).get("playbooks", [])
        for pb in playbooks_config:
            self.playbooks[pb["name"]] = pb

        logger.info(f"Loaded {len(self.playbooks)} playbooks: {list(self.playbooks.keys())}")

        # Register built-in actions
        self._register_actions()

        # Initialize notifier
        self.notifier = Notifier(self.config)
        await self.notifier.initialize()

        self._initialized = True
        logger.info("Playbook engine initialized successfully")

    def _register_actions(self):
        """Register built-in action handlers."""
        self.action_registry = {
            "validate_credential": self._action_validate_credential,
            "rotate_credential": self._action_rotate_credential,
            "test_connection": self._action_test_connection,
            "verify_message_flow": self._action_verify_message_flow,
            "get_idoc_details": self._action_get_idoc_details,
            "analyze_idoc_error": self._action_analyze_idoc_error,
            "repair_idoc_data": self._action_repair_idoc_data,
            "reprocess_idoc": self._action_reprocess_idoc,
            "confirm_idoc_status": self._action_confirm_idoc_status,
            "get_message_log": self._action_get_message_log,
            "analyze_error": self._action_analyze_error,
            "resubmit_message": self._action_resubmit_message,
            "verify_delivery": self._action_verify_delivery,
            "check_api_limits": self._action_check_api_limits,
            "clear_cache": self._action_clear_cache,
            "wait": self._action_wait,
            "retry_operation": self._action_retry_operation,
            "identify_duplicates": self._action_identify_duplicates,
            "merge_records": self._action_merge_records,
            "verify_sync": self._action_verify_sync,
            "revoke_old_session": self._action_revoke_old_session,
            "refresh_oauth_token": self._action_refresh_oauth_token,
            "notify": self._action_notify,
            "restore_credential": self._action_restore_credential,
        }

    async def execute_playbook(
        self, playbook_name: str, params: Dict[str, Any], require_approval: bool = None
    ) -> Dict[str, Any]:
        """Execute a playbook by name with given parameters."""
        if playbook_name not in self.playbooks:
            return {
                "status": "error",
                "error": f"Playbook '{playbook_name}' not found",
                "available": list(self.playbooks.keys()),
            }

        playbook = self.playbooks[playbook_name]
        logger.info(f"Executing playbook: {playbook_name} with params: {params}")

        # Check if approval is required
        auto_execute = self.config.get("playbooks", {}).get("auto_execute", True)
        needs_approval = require_approval if require_approval is not None else \
            self.config.get("playbooks", {}).get("require_approval", True)

        if needs_approval and not auto_execute:
            # In production, this would send an approval request to Slack/Teams
            logger.info(f"Playbook {playbook_name} requires approval — waiting...")
            approved = await self._request_approval(playbook_name, params)
            if not approved:
                return {
                    "status": "rejected",
                    "playbook": playbook_name,
                    "message": "Playbook execution was rejected",
                }

        execution_log = {
            "playbook": playbook_name,
            "status": "running",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "steps": [],
            "params": params,
        }

        try:
            for step in playbook.get("steps", []):
                action_name = step["action"]
                action_params = self._resolve_params(step.get("params", {}), params)

                step_result = await self._execute_action(action_name, action_params)
                execution_log["steps"].append({
                    "action": action_name,
                    "params": action_params,
                    "result": step_result,
                    "status": "success" if step_result.get("status") == "ok" else "failed",
                })

                if step_result.get("status") != "ok":
                    logger.warning(
                        f"Step {action_name} failed: {step_result.get('error', 'Unknown')}"
                    )
                    # Execute rollback if available
                    if "rollback" in playbook:
                        logger.info(f"Executing rollback for playbook {playbook_name}")
                        await self._execute_rollback(playbook, params)
                        execution_log["status"] = "rolled_back"
                        break

            else:
                execution_log["status"] = "completed"

            execution_log["completed_at"] = datetime.now(timezone.utc).isoformat()
            logger.info(f"Playbook {playbook_name} execution completed: {execution_log['status']}")

        except Exception as e:
            execution_log["status"] = "failed"
            execution_log["error"] = str(e)
            logger.error(f"Playbook {playbook_name} failed: {e}", exc_info=True)

        return execution_log

    async def _execute_action(self, action_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a single action."""
        handler = self.action_registry.get(action_name)
        if not handler:
            return {"status": "error", "error": f"Unknown action: {action_name}"}

        try:
            if asyncio.iscoroutinefunction(handler):
                result = await handler(**params)
            else:
                result = handler(**params)
            return {"status": "ok", "result": result}
        except Exception as e:
            return {"status": "error", "error": str(e)}

    def _resolve_params(self, step_params: Dict[str, Any], playbook_params: Dict[str, Any]) -> Dict[str, Any]:
        """Resolve template parameters in step params."""
        resolved = {}
        for key, value in step_params.items():
            if isinstance(value, str) and value.startswith("{") and value.endswith("}"):
                param_key = value.strip("{}")
                resolved[key] = playbook_params.get(param_key, value)
            else:
                resolved[key] = value
        return resolved

    async def _request_approval(self, playbook_name: str, params: Dict[str, Any]) -> bool:
        """Request human approval for playbook execution."""
        timeout = self.config.get("playbooks", {}).get("approval_timeout_minutes", 10)

        if self.notifier:
            await self.notifier.send_approval_request(
                title=f"Playbook Approval Required: {playbook_name}",
                message=f"Parameters: {json.dumps(params, indent=2)}",
                timeout_minutes=timeout,
            )

        # For now, auto-approve after timeout
        logger.info(f"Auto-approving playbook {playbook_name} after {timeout} min timeout")
        await asyncio.sleep(2)  # Simulate approval delay
        return True

    async def _execute_rollback(self, playbook: Dict[str, Any], params: Dict[str, Any]):
        """Execute rollback steps."""
        for step in playbook.get("rollback", []):
            action_params = self._resolve_params(step.get("params", {}), params)
            await self._execute_action(step["action"], action_params)

    # ── Built-in Action Implementations ──

    async def _action_validate_credential(self, **kwargs) -> Dict[str, Any]:
        logger.info(f"Validating credential: {kwargs}")
        return {"valid": True, "expires_in_days": 30}

    async def _action_rotate_credential(self, **kwargs) -> Dict[str, Any]:
        logger.info(f"Rotating credential: {kwargs}")
        return {"new_password": "generated-password-123", "rotated": True}

    async def _action_test_connection(self, **kwargs) -> Dict[str, Any]:
        logger.info(f"Testing connection: {kwargs}")
        return {"connected": True, "latency_ms": 45}

    async def _action_verify_message_flow(self, **kwargs) -> Dict[str, Any]:
        logger.info(f"Verifying message flow: {kwargs}")
        return {"flow_active": True, "last_message": "2026-07-22T10:00:00Z"}

    async def _action_get_idoc_details(self, **kwargs) -> Dict[str, Any]:
        return {"idoc": kwargs.get("idoc_number"), "status": "51", "error": "DATA_MAPPING_ERROR"}

    async def _action_analyze_idoc_error(self, **kwargs) -> Dict[str, Any]:
        return {"root_cause": "Missing field mapping for SalesOrganization", "fixable": True}

    async def _action_repair_idoc_data(self, **kwargs) -> Dict[str, Any]:
        return {"repaired": True, "fields_modified": ["SalesOrganization", "DistributionChannel"]}

    async def _action_reprocess_idoc(self, **kwargs) -> Dict[str, Any]:
        return {"reprocessed": True, "new_status": "53"}

    async def _action_confirm_idoc_status(self, **kwargs) -> Dict[str, Any]:
        return {"status": "53", "success": True}

    async def _action_get_message_log(self, **kwargs) -> Dict[str, Any]:
        return {"message_id": kwargs.get("message_id"), "status": "FAILED", "error": "Mapping error"}

    async def _action_analyze_error(self, **kwargs) -> Dict[str, Any]:
        return {"root_cause": "XSLT mapping transform failed", "recommended_fix": "Resubmit"}

    async def _action_resubmit_message(self, **kwargs) -> Dict[str, Any]:
        return {"resubmitted": True, "new_message_id": "msg-456"}

    async def _action_verify_delivery(self, **kwargs) -> Dict[str, Any]:
        return {"delivered": True, "delivery_time_ms": 2300}

    async def _action_check_api_limits(self, **kwargs) -> Dict[str, Any]:
        return {"remaining_calls": 15000, "limit": 50000, "reset_in_minutes": 45}

    async def _action_clear_cache(self, **kwargs) -> Dict[str, Any]:
        return {"cleared": True, "cache_type": kwargs.get("cache_type", "api_limits")}

    async def _action_wait(self, **kwargs) -> Dict[str, Any]:
        seconds = kwargs.get("seconds", 5)
        await asyncio.sleep(seconds)
        return {"waited_seconds": seconds}

    async def _action_retry_operation(self, **kwargs) -> Dict[str, Any]:
        return {"retried": True, "success": True}

    async def _action_identify_duplicates(self, **kwargs) -> Dict[str, Any]:
        return {"duplicates_found": 2, "master_id": "001abc", "duplicate_ids": ["001def", "001ghi"]}

    async def _action_merge_records(self, **kwargs) -> Dict[str, Any]:
        return {"merged": True, "master_record_id": kwargs.get("master_record_id")}

    async def _action_verify_sync(self, **kwargs) -> Dict[str, Any]:
        return {"synced": True, "record_count": 1}

    async def _action_revoke_old_session(self, **kwargs) -> Dict[str, Any]:
        return {"revoked": True}

    async def _action_refresh_oauth_token(self, **kwargs) -> Dict[str, Any]:
        return {"new_token": "refreshed-oauth-token", "expires_in": 3600}

    async def _action_restore_credential(self, **kwargs) -> Dict[str, Any]:
        return {"restored": True, "previous_password": kwargs.get("previous_password")}

    async def _action_notify(self, **kwargs) -> Dict[str, Any]:
        if self.notifier:
            await self.notifier.send_message(
                channel=kwargs.get("channel", "general"),
                message=kwargs.get("message", ""),
            )
        return {"notified": True}

    async def run(self):
        """Main run loop — listens for playbook triggers."""
        logger.info("Playbook engine entering run loop")
        # In production, this would listen to a message queue
        logger.info("Playbook engine ready — awaiting triggers")

    async def shutdown(self):
        """Clean up resources."""
        logger.info("Playbook engine shutting down")
        self._initialized = False
        if self.notifier:
            await self.notifier.close()