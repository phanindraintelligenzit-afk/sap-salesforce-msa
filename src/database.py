"""
SSMSA Database Models — SQLAlchemy ORM models for ticket, client, and execution persistence.

All models support:
- PostgreSQL async via SQLAlchemy 2.0 style
- Auto-migration on startup (dev mode)
- Multi-tenant client isolation
"""

from datetime import datetime, timezone
from typing import Optional, List
from uuid import uuid4

from sqlalchemy import (
    Column, String, Text, Integer, Float, Boolean, DateTime,
    ForeignKey, Enum as SAEnum, JSON, Index, UniqueConstraint,
    create_engine, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

import enum
import logging

logger = logging.getLogger("ssmsa.models")

# ── Enums ──

class TicketStatus(str, enum.Enum):
    OPEN = "open"
    TRIAGING = "triaging"
    AUTO_CLASSIFIED = "auto_classified"
    PENDING_HUMAN_REVIEW = "pending_human_review"
    PLAYBOOK_EXECUTING = "playbook_executing"
    RESOLVED = "resolved"
    CLOSED = "closed"
    ESCALATED = "escalated"

class Severity(str, enum.Enum):
    P1 = "P1"  # Critical — immediate response
    P2 = "P2"  # High — within 30 min
    P3 = "P3"  # Normal — within 60 min
    P4 = "P4"  # Low — next business day

class PlaybookStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"
    REJECTED = "rejected"

class ClientTier(str, enum.Enum):
    STANDARD = "standard"
    PREMIUM = "premium"
    ENTERPRISE = "enterprise"

# ── Base ──

class Base(DeclarativeBase):
    pass

# ── Models ──

class Client(Base):
    """Multi-tenant client / MSP organization."""
    __tablename__ = "clients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    tier: Mapped[ClientTier] = mapped_column(SAEnum(ClientTier), default=ClientTier.STANDARD)
    contact_email: Mapped[Optional[str]] = mapped_column(String(255))
    slack_channel: Mapped[Optional[str]] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    config_override: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    tickets = relationship("Ticket", back_populates="client")
    slas = relationship("SLAConfig", back_populates="client", uselist=False)

    __table_args__ = (
        Index("ix_clients_slug", "slug"),
        Index("ix_clients_is_active", "is_active"),
    )


class Ticket(Base):
    """Integration support ticket — ingested from various sources."""
    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    external_id: Mapped[Optional[str]] = mapped_column(String(255), comment="Source system ticket ID (ServiceNow, Jira, email)")
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("clients.id"), nullable=False)
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Text] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(50), default="email")  # email, slack, api, servicenow, jira
    status: Mapped[TicketStatus] = mapped_column(SAEnum(TicketStatus), default=TicketStatus.OPEN)
    severity: Mapped[Optional[Severity]] = mapped_column(SAEnum(Severity))
    category: Mapped[Optional[str]] = mapped_column(String(100))
    confidence: Mapped[Optional[float]] = mapped_column(Float)
    auto_classified: Mapped[bool] = mapped_column(Boolean, default=False)
    affected_systems: Mapped[Optional[list]] = mapped_column(JSON)
    recommended_action: Mapped[Optional[str]] = mapped_column(String(100))
    suggested_playbook: Mapped[Optional[str]] = mapped_column(String(100))
    assigned_to: Mapped[Optional[str]] = mapped_column(String(255))
    resolution: Mapped[Optional[Text]] = mapped_column(Text)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    client = relationship("Client", back_populates="tickets")
    playbook_executions = relationship("PlaybookExecution", back_populates="ticket")

    __table_args__ = (
        Index("ix_tickets_client_status", "client_id", "status"),
        Index("ix_tickets_category", "category"),
        Index("ix_tickets_created_at", "created_at"),
    )


class PlaybookExecution(Base):
    """Audit log of playbook executions."""
    __tablename__ = "playbook_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    ticket_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("tickets.id"))
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("clients.id"), nullable=False)
    playbook_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[PlaybookStatus] = mapped_column(SAEnum(PlaybookStatus), default=PlaybookStatus.PENDING)
    params: Mapped[Optional[dict]] = mapped_column(JSON)
    steps_log: Mapped[Optional[list]] = mapped_column(JSON)
    error_message: Mapped[Optional[Text]] = mapped_column(Text)
    triggered_by: Mapped[str] = mapped_column(String(50), default="auto")  # auto, human, api
    approved_by: Mapped[Optional[str]] = mapped_column(String(255))
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    ticket = relationship("Ticket", back_populates="playbook_executions")

    __table_args__ = (
        Index("ix_playbook_exec_client_status", "client_id", "status"),
        Index("ix_playbook_exec_playbook", "playbook_name"),
    )


class SLAConfig(Base):
    """Per-client SLA configuration."""
    __tablename__ = "sla_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("clients.id"), unique=True, nullable=False)
    p1_response_min: Mapped[int] = mapped_column(Integer, default=15)
    p1_resolution_min: Mapped[int] = mapped_column(Integer, default=120)
    p2_response_min: Mapped[int] = mapped_column(Integer, default=30)
    p2_resolution_min: Mapped[int] = mapped_column(Integer, default=480)
    p3_response_min: Mapped[int] = mapped_column(Integer, default=60)
    p3_resolution_min: Mapped[int] = mapped_column(Integer, default=1440)
    business_hours_only: Mapped[bool] = mapped_column(Boolean, default=False)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    client = relationship("Client", back_populates="slas")


class HealthCheckLog(Base):
    """History of integration health checks."""
    __tablename__ = "health_check_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("clients.id"), nullable=False)
    service: Mapped[str] = mapped_column(String(50), nullable=False)  # sap_cpi, salesforce
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # healthy, degraded, unhealthy, disabled
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer)
    error_message: Mapped[Optional[Text]] = mapped_column(Text)
    failure_count: Mapped[int] = mapped_column(Integer, default=0)
    alert_triggered: Mapped[bool] = mapped_column(Boolean, default=False)
    metadata: Mapped[Optional[dict]] = mapped_column(JSON)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_health_check_client_service", "client_id", "service"),
        Index("ix_health_check_checked_at", "checked_at"),
    )


class KnowledgeEntry(Base):
    """Knowledge base entries extracted from resolved tickets."""
    __tablename__ = "knowledge_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("clients.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[Text] = mapped_column(Text, nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(100))
    source_ticket_id: Mapped[Optional[str]] = mapped_column(String(36))
    tags: Mapped[Optional[list]] = mapped_column(JSON)
    embedding_id: Mapped[Optional[str]] = mapped_column(String(100))
    usage_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_knowledge_category", "category"),
        Index("ix_knowledge_client_category", "client_id", "category"),
    )


# ── Engine Factory ──

def create_db_engine(database_url: str, echo: bool = False):
    """Create an async SQLAlchemy engine."""
    return create_async_engine(database_url, echo=echo, pool_size=10, max_overflow=20)


def create_session_factory(engine):
    """Create an async session factory."""
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db(engine):
    """Create all tables (dev/init mode)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created/verified successfully")


async def dispose_db(engine):
    """Dispose of the database engine."""
    await engine.dispose()
    logger.info("Database engine disposed")