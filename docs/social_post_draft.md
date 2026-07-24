# Social Post Draft — Not for publication without verification

---

**Headline: We built an AI Agent for SAP-Salesforce Integration Managed Services**

Enterprises running SAP + Salesforce integrations face a constant firehose of tickets: integration failures, IDOC errors, credential expiries, sync gaps, rate limits. Manual triage burns hours, knowledge is siloed, and SLAs slip.

We built SSMSA — the SAP-Salesforce Managed Service Agent.

**What it does:**
• AI Ticket Triage — LLM classifies integration tickets into 10 categories with confidence scoring, auto-routing P1s to the right playbook
• Integration Health Monitor — Real-time polling of SAP CPI + Salesforce APIs, alerts on failure cascades
• Automated Remediation — 6 playbooks for credential rotation, IDOC reprocessing, message resubmission, session reconnection, rate limit clearance, and duplicate merge
• RAG Knowledge Base — Vector store built from resolved tickets; engineers get resolution suggestions in seconds
• Multi-channel Notifications — Slack, Email, Webhooks

**Tech stack:** LangGraph, GPT-4o / Claude / DeepSeek V3, ChromaDB, PostgreSQL, Docker Compose, Prometheus + Grafana, SAP CPI REST API, Salesforce REST API

**Architecture:** Multi-agent orchestration with Triage Agent → Health Monitor → Playbook Engine → Knowledge Base Agent, all running on a shared event bus with PostgreSQL persistence.

**Key design decisions:**
- Configurable LLM provider (OpenAI, Anthropic, DeepSeek) — no vendor lock-in
- All playbooks have rollback steps — automated remediation doesn't mean risky remediation
- Confidence threshold (0.85) auto-routes low-confidence tickets to human review
- Docker Compose deployment with monitoring stack included

**What's next:**
- Multi-tenant MSP mode
- SAP S/4HANA Cloud API integration
- Salesforce Agentforce native integration
- A2A protocol support for cross-agent orchestration

**Repo:** https://github.com/phanindraintelligenzit-afk/sap-salesforce-msa

#EnterpriseAI #SAP #Salesforce #ManagedServices #AI #Agents #Automation #LangGraph #GenerativeAI