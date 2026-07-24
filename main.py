"""
SAP-Salesforce Managed Service Agent (SSMSA) — Main Entry Point

Usage:
    python main.py --mode triage          # Run ticket triage agent
    python main.py --mode monitor         # Run integration health monitor
    python main.py --mode playbook        # Execute a specific playbook
    python main.py --mode sla             # Run SLA dashboard
    python main.py --mode metrics         # Start Prometheus metrics exporter
    python main.py --mode all             # Run all agents
    python main.py --mode interactive     # Interactive CLI mode
"""

import os
import sys
import asyncio
import argparse
import logging
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from src.config.loader import ConfigLoader
from src.agents.triage_agent import TriageAgent
from src.agents.health_monitor import HealthMonitor
from src.agents.playbook_engine import PlaybookEngine
from src.agents.kb_agent import KnowledgeBaseAgent
from src.agents.sla_dashboard import SLADashboard
from src.agents.multi_tenant import MultiTenantManager
from src.agents.metrics import MetricsExporter
from src.integrations.notifier import Notifier
from src.integrations.slack_client import SlackClient


def setup_logging(log_level: str = "INFO"):
    logging.basicConfig(
        level=getattr(logging, log_level),
        format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    return logging.getLogger("ssmsa")


async def run_triage_agent(config: dict, logger: logging.Logger):
    """Run the ticket triage agent."""
    logger.info("Starting Triage Agent...")
    agent = TriageAgent(config)
    await agent.initialize()
    await agent.run()
    await agent.shutdown()


async def run_health_monitor(config: dict, logger: logging.Logger):
    """Run integration health monitoring."""
    logger.info("Starting Health Monitor...")
    monitor = HealthMonitor(config)
    await monitor.initialize()
    await monitor.run()
    await monitor.shutdown()


async def run_playbook_engine(config: dict, logger: logging.Logger):
    """Run the incident playbook engine."""
    logger.info("Starting Playbook Engine...")
    engine = PlaybookEngine(config)
    await engine.initialize()
    await engine.run()
    await engine.shutdown()


async def run_kb_sync(config: dict, logger: logging.Logger):
    """Run knowledge base sync."""
    logger.info("Starting Knowledge Base Agent...")
    kb = KnowledgeBaseAgent(config)
    await kb.initialize()
    await kb.sync()
    logger.info("Knowledge base sync complete.")


async def run_sla_dashboard(config: dict, logger: logging.Logger):
    """Run SLA dashboard with sample metrics."""
    logger.info("Starting SLA Dashboard...")
    sla = SLADashboard(config)
    demo_tickets = [
        {"id": "TKT-001", "severity": "P1", "client_id": "default", "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc)},
        {"id": "TKT-002", "severity": "P2", "client_id": "default", "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc)},
        {"id": "TKT-003", "severity": "P3", "client_id": "default", "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc)},
    ]
    metrics = sla.get_dashboard_metrics(demo_tickets)
    logger.info(f"SLA Dashboard: {metrics['compliance_rate']}% compliance across {metrics['total_tickets']} tickets")
    print(f"\nSLA Dashboard Summary:")
    print(f"  Total Tickets: {metrics['total_tickets']}")
    print(f"  Compliance Rate: {metrics['compliance_rate']}%")
    print(f"  Breaches: {metrics['breached']}")
    print(f"  By Severity: {metrics['by_severity']}")


async def run_metrics_exporter(config: dict, logger: logging.Logger):
    """Start Prometheus metrics exporter."""
    logger.info("Starting Metrics Exporter...")
    metrics = MetricsExporter(config)
    metrics.initialize()
    port = config.get("monitoring", {}).get("prometheus_port", 8000)
    await metrics.start_server(port=port)
    logger.info(f"Metrics exporter running on port {port} — press Ctrl+C to stop")
    try:
        while True:
            await asyncio.sleep(60)
    except asyncio.CancelledError:
        logger.info("Metrics exporter stopped")


async def run_all(config: dict, logger: logging.Logger):
    """Run all agent components concurrently."""
    logger.info("Starting all SSMSA agents...")

    triage = TriageAgent(config)
    monitor = HealthMonitor(config)
    engine = PlaybookEngine(config)
    kb = KnowledgeBaseAgent(config)
    metrics = MetricsExporter(config)
    metrics.initialize()

    await asyncio.gather(
        triage.initialize(),
        monitor.initialize(),
        engine.initialize(),
        kb.initialize(),
    )

    # Start metrics server in background
    port = config.get("monitoring", {}).get("prometheus_port", 8000)
    await metrics.start_server(port=port)

    # Run triage and monitor as parallel tasks
    await asyncio.gather(
        triage.run(),
        monitor.run(),
        engine.run(),
    )


async def run_interactive(config: dict, logger: logging.Logger):
    """Interactive CLI mode for manual operations."""
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table

    console = Console()
    console.print(Panel.fit(
        "[bold blue]SAP-Salesforce Managed Service Agent (SSMSA)[/bold blue]\n"
        "[italic]Enterprise AI Agent for Integration Managed Services[/italic]"
    ))

    while True:
        console.print("\n[bold]Available Commands:[/bold]")
        console.print("  1. Classify a ticket")
        console.print("  2. Check integration health")
        console.print("  3. Execute a playbook")
        console.print("  4. Search knowledge base")
        console.print("  5. Show SLA dashboard")
        console.print("  6. Multi-tenant MSP dashboard")
        console.print("  7. Exit")

        choice = console.input("\n[bold yellow]Select option (1-7):[/bold yellow] ")

        if choice == "1":
            ticket_text = console.input("Paste ticket description: ")
            agent = TriageAgent(config)
            await agent.initialize()
            result = await agent.classify_ticket({"description": ticket_text})
            console.print(f"[green]Classification: {result}[/green]")

        elif choice == "2":
            agent = TriageAgent(config)
            await agent.initialize()
            health = await agent.check_integration_health()
            table = Table(title="Integration Health")
            table.add_column("Service", style="cyan")
            table.add_column("Status", style="magenta")
            table.add_column("Latency", style="green")
            for svc, status in health.items():
                table.add_row(svc, status["status"], str(status.get("latency_ms", "N/A")))
            console.print(table)

        elif choice == "3":
            playbook_name = console.input("Playbook name: ")
            params = console.input("Parameters (JSON): ")
            import json
            try:
                params_dict = json.loads(params) if params else {}
            except json.JSONDecodeError:
                console.print("[red]Invalid JSON[/red]")
                continue
            engine = PlaybookEngine(config)
            await engine.initialize()
            result = await engine.execute_playbook(playbook_name, params_dict)
            console.print(f"[green]Result: {result}[/green]")

        elif choice == "4":
            query = console.input("Search query: ")
            kb = KnowledgeBaseAgent(config)
            await kb.initialize()
            results = await kb.search(query)
            for r in results:
                console.print(f"[cyan]{r['title']}[/cyan]: {r['content'][:200]}...")

        elif choice == "5":
            sla = SLADashboard(config)
            demo_tickets = [
                {"id": "TKT-001", "severity": "P1", "client_id": "default",
                 "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc)},
                {"id": "TKT-002", "severity": "P2", "client_id": "default",
                 "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc)},
            ]
            metrics = sla.get_dashboard_metrics(demo_tickets)
            table = Table(title="SLA Dashboard")
            table.add_column("Metric", style="cyan")
            table.add_column("Value", style="green")
            table.add_row("Total Tickets", str(metrics["total_tickets"]))
            table.add_row("Compliance Rate", f"{metrics['compliance_rate']}%")
            table.add_row("Breaches", str(metrics["breached"]))
            console.print(table)

        elif choice == "6":
            msp = MultiTenantManager(config)
            msp.register_tenant("client-1", "Acme Corp", "enterprise")
            msp.register_tenant("client-2", "Beta Inc", "premium")
            dashboard = msp.get_msp_dashboard()
            table = Table(title="MSP Dashboard")
            table.add_column("Tenant", style="cyan")
            table.add_column("Tier", style="magenta")
            table.add_column("Tickets", style="green")
            for t in dashboard["tenants"]:
                table.add_row(t["name"], t["tier"], str(t["stats"]["total_tickets"]))
            console.print(table)
            console.print(f"[bold]Average SLA Compliance:[/bold] {dashboard['avg_sla_compliance']}%")

        elif choice == "7":
            console.print("[bold]Goodbye![/bold]")
            break


def main():
    parser = argparse.ArgumentParser(
        description="SAP-Salesforce Managed Service Agent (SSMSA)"
    )
    parser.add_argument(
        "--mode",
        type=str,
        choices=["triage", "monitor", "playbook", "kb", "sla", "metrics", "all", "interactive"],
        default="triage",
        help="Agent mode to run"
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to custom config file"
    )
    parser.add_argument(
        "--log-level",
        type=str,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level"
    )

    args = parser.parse_args()

    logger = setup_logging(args.log_level)
    logger.info(f"SSMSA v1.1.0 starting in mode: {args.mode}")

    try:
        # Load configuration
        config_loader = ConfigLoader(args.config)
        config = config_loader.load()

        # Run the selected mode
        if args.mode == "triage":
            asyncio.run(run_triage_agent(config, logger))
        elif args.mode == "monitor":
            asyncio.run(run_health_monitor(config, logger))
        elif args.mode == "playbook":
            asyncio.run(run_playbook_engine(config, logger))
        elif args.mode == "kb":
            asyncio.run(run_kb_sync(config, logger))
        elif args.mode == "sla":
            asyncio.run(run_sla_dashboard(config, logger))
        elif args.mode == "metrics":
            asyncio.run(run_metrics_exporter(config, logger))
        elif args.mode == "all":
            asyncio.run(run_all(config, logger))
        elif args.mode == "interactive":
            asyncio.run(run_interactive(config, logger))

    except KeyboardInterrupt:
        logger.info("SSMSA shutting down...")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()