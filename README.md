# SAP-Salesforce Managed Service Agent (SSMSA)

> **Enterprise AI Agent for SAP-Salesforce Integration Managed Services**
> Built by [IntelligenzIT Corp.](https://github.com/phanindraintelligenzit-afk)

SSMSA is an intelligent managed services agent that automates ticket triage, incident response, health monitoring, SLA compliance, and knowledge management for enterprise SAP-Salesforce integration landscapes. Built for MSPs and enterprise IT teams managing complex SAP-Salesforce middleware ecosystems.

## The Problem

Enterprise SAP-Salesforce integrations are notoriously complex. MSPs face:

- **High ticket volume**: 40%+ of L1 tickets are simple re-runs, credential resets, or known issues
- **Slow triage**: Manual categorization of integration tickets takes 15-30 minutes per ticket
- **Siloed knowledge**: Resolution steps live in engineers' heads or scattered wikis
- **Missed SLAs**: Delayed detection of failing integration flows causes cascading business impact
- **Repetitive incidents**: Same root causes recur across multiple clients
- **Multi-tenant complexity**: MSPs managing dozens of clients lack unified visibility

## What SSMSA Does

| Capability | Description |
|---|---|
| **AI Ticket Triage** | Auto-categorizes, prioritizes, and routes SAP-Salesforce integration tickets using LLM-powered classification (10 categories, configurable confidence threshold) |
| **Integration Health Monitor** | Polls SAP CPI/PI/PO, Salesforce APIs, and S/4HANA Cloud to detect failed message flows, IDOC errors, and sync gaps |
| **Incident Playbook Engine** | Executes automated remediation playbooks for common issues (credential rotation, IDOC reprocess, message resubmit, session reconnect, cache clear, duplicate merge) |
| **Knowledge Base Generator** | Extracts resolution patterns from resolved tickets and builds a searchable vector knowledge base (ChromaDB + RAG) |
| **SLA Dashboard** | Real-time SLA tracking per client, severity, and integration type with breach alerts |
| **Multi-Tenant MSP Mode** | Tenant isolation, per-client SLA overrides, and consolidated MSP dashboard |
| **Prometheus Metrics** | Full metrics exposition for Grafana dashboards (ticket throughput, health status, SLA compliance, playbook success rates) |
| **Slack / Email / ITSM Integration** | Bi-directional notifications, ticket creation, approval workflows, and status updates |

## Tech Stack

| Layer | Technology |
|---|---|
| **Agent Framework** | LangGraph / CrewAI with custom tool registry |
| **LLM Backend** | OpenAI GPT-4o / Claude 3.5 Sonnet / DeepSeek V3 (configurable, no vendor lock-in) |
| **Vector Store** | ChromaDB / Qdrant for RAG knowledge retrieval |
| **Integration Runtime** | Python 3.11+ with async I/O (httpx, asyncio) |
| **SAP Connectors** | PyRFC (SAP NetWeaver), CPI REST API Client, IDOC parser, S/4HANA Cloud OData v4 Client |
| **Salesforce Connectors** | Simple-Salesforce, Salesforce Bulk API, REST API |
| **Monitoring** | Prometheus metrics + Grafana dashboards (Docker Compose included) |
| **Notifications** | Slack SDK, SendGrid, SMTP, Webhooks |
| **Database** | PostgreSQL (async via SQLAlchemy 2.0 + asyncpg) |
| **Deployment** | Docker + Kubernetes, or AWS ECS / Azure AKS |

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                        SSMSA Agent Core                          │
│  ┌──────────┐  ┌──────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │ Triage   │  │ Health   │  │ Playbook     │  │ Knowledge    │ │
│  │ Agent    │  │ Monitor  │  │ Engine       │  │ Base Agent   │ │
│  └────┬─────┘  └────┬─────┘  └──────┬───────┘  └──────┬───────┘ │
│       │              │              │                  │         │
│  ┌────▼──────────────▼──────────────▼──────────────────▼──────┐ │
│  │                      Tool Registry                         │ │
│  │  SAP CPI │ Salesforce │ S/4HANA │ IDOC │ Email │ KB │ SLA │ │
│  └────────────────────────────────────────────────────────────┘ │
│       │              │              │                  │         │
│  ┌────▼──────────────▼──────────────▼──────────────────▼──────┐ │
│  │              Multi-Tenant Manager (MSP Mode)                │ │
│  │  Client A │ Client B │ Client C │ ... │ MSP Dashboard     │ │
│  └────────────────────────────────────────────────────────────┘ │
└──────────────────────────┬──────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────────┐
│                    Integration Layer                             │
│  SAP CPI/PO ↔ Salesforce ↔ S/4HANA ↔ ITSM ↔ Slack ↔ Email     │
│  Prometheus ↔ Grafana ↔ PostgreSQL ↔ ChromaDB                  │
└─────────────────────────────────────────────────────────────────┘
```

## Quick Start

```bash
# Clone the repo
git clone https://github.com/phanindraintelligenzit-afk/sap-salesforce-msa.git
cd sap-salesforce-msa

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your SAP, Salesforce, and Slack credentials

# Run the agent interactively
python main.py --mode interactive

# Start monitoring
python main.py --mode monitor

# Run SLA dashboard
python main.py --mode sla

# Start metrics server
python main.py --mode metrics

# Run all agents
python main.py --mode all
```

## Docker Deployment

```bash
docker-compose up -d
```

This starts: SSMSA Triage, Monitor, Playbook containers, PostgreSQL, ChromaDB, Prometheus (port 9090), and Grafana (port 3000).

## Configuration

All configuration lives in `src/config/`:

- `settings.yaml` — Agent behavior, LLM provider, logging, SLA thresholds, categories
- `playbooks.yaml` — 6 incident playbook definitions with rollback steps
- `integrations.yaml` — SAP CPI, S/4HANA, Salesforce, Slack, Email connections

Environment variables override YAML settings (see `.env.example`).

## Capabilities Deep Dive

### AI Ticket Triage
- 10 classification categories: CONNECTION_FAILURE, DATA_SYNC_ERROR, CREDENTIAL_EXPIRY, IDOC_FAILURE, MAPPING_ERROR, PERFORMANCE_DEGRADATION, SCHEMA_CHANGE, RATE_LIMIT, DUPLICATE_RECORD, UNKNOWN
- Configurable confidence threshold (default 0.85) — low-confidence tickets auto-routed to human review
- Supports OpenAI, Anthropic, DeepSeek, and local LLMs
- Batch classification with parallel processing

### Automated Remediation Playbooks
| Playbook | Issue | Steps |
|---|---|---|
| `reset_sap_credential` | Credential failure / RFC logon failed | Validate → Rotate → Test → Verify → Notify |
| `reprocess_idoc` | IDOC processing failure | Get details → Analyze → Repair → Reprocess → Confirm → Notify |
| `resubmit_cpi_message` | CPI message failure | Get log → Analyze → Resubmit → Verify delivery → Notify |
| `clear_salesforce_api_cache` | API rate limit exceeded | Check limits → Clear cache → Wait → Retry → Notify |
| `resolve_duplicate_records` | Duplicate records across systems | Identify → Merge → Verify sync → Notify |
| `reconnect_salesforce_session` | Session / OAuth token expired | Revoke old → Refresh token → Test → Notify |

All playbooks have rollback steps for safe remediation.

### SLA Dashboard
- Per-client SLA thresholds (P1: 15min response, 2hr resolution; P2: 30min/8hr; P3: 60min/24hr)
- Real-time compliance rate calculation
- Breach detection and alerting
- Prometheus metrics integration

### Multi-Tenant MSP Mode
- Isolated tenant configurations
- Per-client SLA overrides
- Tiered service levels (Standard, Premium, Enterprise)
- Consolidated MSP dashboard with aggregate metrics

## Project Structure

```
sap-salesforce-msa/
├── main.py                        # Entry point (all modes)
├── requirements.txt               # Python dependencies
├── Dockerfile                     # Docker image
├── docker-compose.yml             # Full stack deployment
├── prometheus.yml                 # Prometheus scrape config
├── .env.example                   # Environment template
├── src/
│   ├── __init__.py
│   ├── database.py                # SQLAlchemy models (Client, Ticket, PlaybookExecution, SLA, HealthCheck, Knowledge)
│   ├── config/
│   │   ├── __init__.py
│   │   ├── loader.py              # YAML + env config loader
│   │   ├── settings.yaml          # Agent settings, SLA thresholds, categories
│   │   └── playbooks.yaml         # Incident playbook definitions
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── triage_agent.py        # LLM-powered ticket classification
│   │   ├── health_monitor.py      # Integration health polling
│   │   ├── playbook_engine.py     # Automated remediation engine
│   │   ├── kb_agent.py            # RAG knowledge base agent
│   │   ├── sla_dashboard.py       # Real-time SLA tracking
│   │   ├── multi_tenant.py        # MSP multi-tenant manager
│   │   └── metrics.py             # Prometheus metrics exporter
│   └── integrations/
│       ├── __init__.py
│       ├── sap_cpi_client.py      # SAP CPI REST API client
│       ├── salesforce_client.py   # Salesforce REST API client
│       ├── s4hana_client.py       # SAP S/4HANA Cloud OData v4 client
│       ├── notifier.py            # Multi-channel notification dispatcher
│       └── slack_client.py        # Slack Web API client
├── tests/
│   └── test_agents.py             # Test suite (pytest)
├── docs/
│   └── social_post_draft.md       # Social media content draft
└── notebooks/
    └── create_notion_page.py      # Notion page creation script
```

## Testing

```bash
pytest tests/ -v
pytest tests/ --cov=src --cov-report=term-missing
```

## Extending

### Add a New Playbook

```yaml
# src/config/playbooks.yaml
- name: "reset_sap_credential"
  triggers:
    - pattern: "CREDENTIAL_FAILURE"
    - pattern: "RFC_LOGON_FAILED"
  steps:
    - action: "rotate_credential"
      params:
        system: "{system_id}"
        user: "{user_name}"
    - action: "test_connection"
    - action: "verify_message_flow"
```

### Add a Custom Tool

```python
# src/tools/my_custom_tool.py
from src.tools.base import BaseTool

class MyCustomTool(BaseTool):
    name = "my_custom_tool"
    description = "Does something useful"

    def execute(self, **kwargs):
        # Your logic here
        return {"status": "ok", "result": "done"}
```

## Roadmap

- [x] Ticket triage agent (LLM-powered categorization + prioritization)
- [x] Integration health monitor (SAP CPI + Salesforce API polling)
- [x] Incident playbook engine (automated remediation with rollback)
- [x] Knowledge base generator (vector store + RAG)
- [x] SLA dashboard with real-time alerts
- [x] Multi-tenant MSP mode
- [x] SAP S/4HANA Cloud API integration
- [x] Prometheus metrics + Grafana integration
- [ ] Salesforce Agentforce native integration
- [ ] A2A protocol support for cross-agent orchestration
- [ ] Automated ticket ingestion from ServiceNow/Jira webhooks
- [ ] LLM fine-tuning on client-specific integration patterns

## License

Proprietary — Enterprise License. Copyright © 2026 IntelligenzIT Corp.