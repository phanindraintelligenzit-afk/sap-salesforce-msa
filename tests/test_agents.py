"""
Tests for the SAP-Salesforce MSA Triage Agent.
"""

import pytest
import json
from unittest.mock import AsyncMock, patch
from datetime import datetime, timezone


@pytest.fixture
def sample_ticket():
    return {
        "id": "TKT-001",
        "subject": "SAP to Salesforce order sync failure",
        "description": (
            "Sales orders created in SAP ECC are not syncing to Salesforce. "
            "The CPI iFlow 'SAP2SF_OrderSync' is showing status FAILED. "
            "Error: 'Destination unreachable: timeout after 30s'. "
            "This has been happening since the last Salesforce maintenance window."
        ),
        "source": "email",
    }


@pytest.fixture
def sample_config():
    return {
        "agent": {
            "llm": {
                "provider": "openai",
                "model": "gpt-4o",
                "temperature": 0.1,
                "max_tokens": 4096,
            }
        },
        "triage": {
            "auto_classify_threshold": 0.85,
            "categories": [
                {
                    "name": "CONNECTION_FAILURE",
                    "description": "SAP-Salesforce connection or integration flow failure",
                    "priority": "P1",
                },
                {
                    "name": "DATA_SYNC_ERROR",
                    "description": "Data synchronization mismatch between SAP and Salesforce",
                    "priority": "P2",
                },
                {
                    "name": "UNKNOWN",
                    "description": "Unclassified issue",
                    "priority": "P3",
                },
            ],
        },
        "env": {"OPENAI_API_KEY": "sk-test-key"},
    }


class TestTriageAgent:
    """Test the triage agent's classification logic."""

    @pytest.mark.asyncio
    async def test_initialization(self, sample_config):
        """Test that the agent initializes correctly."""
        from src.agents.triage_agent import TriageAgent

        agent = TriageAgent(sample_config)
        assert agent._initialized is False

        with patch.object(agent, 'llm', None):
            await agent.initialize()
            assert agent._initialized is True

    @pytest.mark.asyncio
    async def test_classify_connection_failure(self, sample_config, sample_ticket):
        """Test classification of a connection failure ticket."""
        from src.agents.triage_agent import TriageAgent

        agent = TriageAgent(sample_config)
        agent.llm = AsyncMock()
        agent.llm.ainvoke.return_value = type('obj', (object,), {
            'content': json.dumps({
                "category": "CONNECTION_FAILURE",
                "confidence": 0.95,
                "priority": "P1",
                "summary": "CPI iFlow SAP2SF_OrderSync failing due to timeout after Salesforce maintenance",
                "affected_systems": ["SAP ECC", "Salesforce", "SAP CPI"],
                "recommended_action": "auto-remediate",
                "playbook": "resubmit_cpi_message",
            })
        })
        agent._initialized = True

        result = await agent.classify_ticket(sample_ticket)

        assert result["category"] == "CONNECTION_FAILURE"
        assert result["priority"] == "P1"
        assert result["confidence"] >= 0.85
        assert result["auto_classified"] is True
        assert "SAP CPI" in result["affected_systems"]

    @pytest.mark.asyncio
    async def test_classify_low_confidence(self, sample_config, sample_ticket):
        """Test that low confidence tickets go to human review."""
        from src.agents.triage_agent import TriageAgent

        agent = TriageAgent(sample_config)
        agent.llm = AsyncMock()
        agent.llm.ainvoke.return_value = type('obj', (object,), {
            'content': json.dumps({
                "category": "UNKNOWN",
                "confidence": 0.45,
                "priority": "P3",
                "summary": "Unclear issue description",
                "affected_systems": [],
                "recommended_action": "human_review",
                "playbook": None,
            })
        })
        agent._initialized = True

        result = await agent.classify_ticket(sample_ticket)

        assert result["auto_classified"] is False
        assert result["recommended_action"] == "human_review"

    @pytest.mark.asyncio
    async def test_llm_error_handling(self, sample_config, sample_ticket):
        """Test graceful handling of LLM failure."""
        from src.agents.triage_agent import TriageAgent

        agent = TriageAgent(sample_config)
        agent.llm = AsyncMock()
        agent.llm.ainvoke.side_effect = Exception("LLM service unavailable")
        agent._initialized = True

        result = await agent.classify_ticket(sample_ticket)

        assert result["category"] == "UNKNOWN"
        assert result["auto_classified"] is False
        assert "error" in result


class TestPlaybookEngine:
    """Test the playbook engine's execution logic."""

    @pytest.mark.asyncio
    async def test_execute_playbook(self, sample_config):
        """Test executing a playbook successfully."""
        from src.agents.playbook_engine import PlaybookEngine

        # Add playbooks to config
        sample_config["playbooks_config"] = {
            "playbooks": [
                {
                    "name": "test_playbook",
                    "description": "Test playbook",
                    "triggers": [{"pattern": "TEST"}],
                    "severity": ["P3"],
                    "steps": [
                        {"action": "wait", "params": {"seconds": 1}},
                        {"action": "notify", "params": {"channel": "test", "message": "Done"}},
                    ],
                }
            ]
        }

        engine = PlaybookEngine(sample_config)
        await engine.initialize()

        result = await engine.execute_playbook("test_playbook", {})

        assert result["status"] == "completed"
        assert len(result["steps"]) == 2
        assert result["steps"][0]["action"] == "wait"

    @pytest.mark.asyncio
    async def test_playbook_not_found(self, sample_config):
        """Test error handling for unknown playbooks."""
        from src.agents.playbook_engine import PlaybookEngine

        engine = PlaybookEngine(sample_config)
        await engine.initialize()

        result = await engine.execute_playbook("nonexistent_playbook", {})

        assert result["status"] == "error"
        assert "not found" in result["error"]


class TestKnowledgeBase:
    """Test the knowledge base agent."""

    @pytest.mark.asyncio
    async def test_index_and_search(self, sample_config):
        """Test indexing and searching knowledge entries."""
        from src.agents.kb_agent import KnowledgeBaseAgent

        kb = KnowledgeBaseAgent(sample_config)
        await kb.initialize()

        # Index a ticket
        ticket = {
            "id": "TKT-001",
            "subject": "CPI connection timeout",
            "description": "CPI iFlow failing with timeout",
            "category": "CONNECTION_FAILURE",
            "resolution": "Restarted CPI runtime node and resubmitted messages",
            "playbook_used": "resubmit_cpi_message",
            "resolved_at": "2026-07-22T10:00:00Z",
        }

        # Since ChromaDB may not be available in test, just verify the logic
        entries = kb._extract_knowledge_entries(ticket)
        assert len(entries) == 1
        assert "CPI connection timeout" in entries[0]["title"]
        assert entries[0]["metadata"]["category"] == "CONNECTION_FAILURE"