"""
SSMSA Triage Agent — AI-powered ticket classification and routing.

Uses LLM to classify incoming SAP-Salesforce integration tickets,
assign priority, and route to the appropriate queue or playbook.
"""

import json
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage

logger = logging.getLogger("ssmsa.agents.triage")


class TriageAgent:
    """AI-powered ticket triage and classification agent."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.llm = None
        self.categories = []
        self.auto_classify_threshold = 0.85
        self._initialized = False

    async def initialize(self):
        """Initialize the LLM and load configuration."""
        if self._initialized:
            return

        agent_cfg = self.config.get("agent", {})
        llm_cfg = agent_cfg.get("llm", {})
        triage_cfg = self.config.get("triage", {})

        provider = llm_cfg.get("provider", "openai")
        model = llm_cfg.get("model", "gpt-4o")
        temperature = llm_cfg.get("temperature", 0.1)
        max_tokens = llm_cfg.get("max_tokens", 4096)

        self.categories = triage_cfg.get("categories", [])
        self.auto_classify_threshold = triage_cfg.get("auto_classify_threshold", 0.85)

        # Initialize LLM based on provider
        if provider == "openai":
            api_key = llm_cfg.get("api_key") or self.config.get("env", {}).get("OPENAI_API_KEY")
            self.llm = ChatOpenAI(
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                api_key=api_key,
            )
            logger.info(f"Initialized OpenAI LLM: {model}")

        elif provider == "anthropic":
            api_key = llm_cfg.get("anthropic_api_key") or self.config.get("env", {}).get("ANTHROPIC_API_KEY")
            self.llm = ChatAnthropic(
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                api_key=api_key,
            )
            logger.info(f"Initialized Anthropic LLM: {model}")

        elif provider == "deepseek":
            api_key = llm_cfg.get("deepseek_api_key") or self.config.get("env", {}).get("DEEPSEEK_API_KEY")
            self.llm = ChatOpenAI(
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                api_key=api_key,
                base_url="https://api.deepseek.com/v1",
            )
            logger.info(f"Initialized DeepSeek LLM: {model}")

        else:
            raise ValueError(f"Unsupported LLM provider: {provider}")

        self._initialized = True
        logger.info("Triage agent initialized successfully")

    def _build_classification_prompt(self) -> str:
        """Build the system prompt for ticket classification."""
        categories_str = "\n".join(
            f"- {cat['name']}: {cat['description']} (Priority: {cat.get('priority', 'P3')})"
            for cat in self.categories
        )

        return f"""You are an expert SAP-Salesforce Integration Managed Services engineer.
Your task is to classify incoming support tickets for an enterprise SAP-Salesforce integration landscape.

Available categories:
{categories_str}

For each ticket, return a JSON object with:
- "category": One of the categories above
- "confidence": Float 0.0-1.0 indicating your confidence
- "priority": P1/P2/P3 based on severity
- "summary": One-line summary of the issue
- "affected_systems": List of affected systems (SAP, Salesforce, CPI, etc.)
- "recommended_action": Suggested next step (e.g., "auto-remediate", "escalate", "investigate")
- "playbook": Name of the playbook to execute, if applicable

Respond ONLY with valid JSON, no other text."""

    async def classify_ticket(self, ticket: Dict[str, Any]) -> Dict[str, Any]:
        """Classify a single ticket using the LLM."""
        if not self._initialized:
            await self.initialize()

        description = ticket.get("description", "")
        subject = ticket.get("subject", "")
        source = ticket.get("source", "email")

        ticket_text = f"Subject: {subject}\nDescription: {description}\nSource: {source}"

        messages = [
            SystemMessage(content=self._build_classification_prompt()),
            HumanMessage(content=ticket_text),
        ]

        try:
            response = await self.llm.ainvoke(messages)
            result = json.loads(response.content.strip())

            # Add metadata
            result["ticket_id"] = ticket.get("id", "unknown")
            result["classified_at"] = datetime.now(timezone.utc).isoformat()
            result["auto_classified"] = result.get("confidence", 0) >= self.auto_classify_threshold

            logger.info(
                f"Ticket {result.get('ticket_id')} classified as {result.get('category')} "
                f"(confidence: {result.get('confidence', 0):.2f}, "
                f"auto: {result.get('auto_classified')})"
            )

            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {e}")
            return {
                "ticket_id": ticket.get("id", "unknown"),
                "category": "UNKNOWN",
                "confidence": 0.0,
                "priority": "P3",
                "summary": "Classification failed — LLM returned invalid JSON",
                "affected_systems": [],
                "recommended_action": "human_review",
                "auto_classified": False,
                "error": str(e),
            }

    async def batch_classify(self, tickets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Classify multiple tickets in parallel."""
        import asyncio
        tasks = [self.classify_ticket(t) for t in tickets]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        processed = []
        for i, r in enumerate(results):
            if isinstance(r, Exception):
                processed.append({
                    "ticket_id": tickets[i].get("id", "unknown"),
                    "category": "UNKNOWN",
                    "confidence": 0.0,
                    "priority": "P3",
                    "summary": f"Classification failed: {str(r)}",
                    "affected_systems": [],
                    "recommended_action": "human_review",
                    "auto_classified": False,
                })
            else:
                processed.append(r)

        return processed

    async def check_integration_health(self) -> Dict[str, Any]:
        """Quick health check of the integration endpoints."""
        health = {
            "sap_cpi": {"status": "unknown", "latency_ms": None},
            "salesforce": {"status": "unknown", "latency_ms": None},
            "llm_service": {"status": "unknown", "latency_ms": None},
        }

        # Check LLM availability
        import time
        try:
            start = time.time()
            msg = [HumanMessage(content="Reply with just the word 'ok'")]
            await self.llm.ainvoke(msg)
            health["llm_service"] = {
                "status": "healthy",
                "latency_ms": int((time.time() - start) * 1000),
            }
        except Exception as e:
            health["llm_service"] = {"status": "unhealthy", "error": str(e)}

        return health

    async def run(self):
        """Main run loop — polls for tickets and classifies them."""
        logger.info("Triage agent entering run loop")
        # In production, this would poll a queue (e.g., Kafka, SQS, or DB)
        # For now, this is a placeholder that logs readiness
        logger.info("Triage agent ready — awaiting tickets via API or queue")

    async def shutdown(self):
        """Clean up resources."""
        logger.info("Triage agent shutting down")
        self._initialized = False