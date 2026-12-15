from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class AgentRunLog(Base):
    """Execution audit trail for autonomous AI revenue agents."""

    __tablename__ = "ai_agent_run_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    target_entity_type: Mapped[str] = mapped_column(String(30), default="lead", server_default="lead")
    target_entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)

    status: Mapped[str] = mapped_column(String(20), default="completed", server_default="completed")
    input_context: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    output_summary: Mapped[str] = mapped_column(Text, nullable=False)
    recommendations: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")

    confidence_score: Mapped[float] = mapped_column(Float, default=0.9, server_default="0.9")
    tokens_used: Mapped[int] = mapped_column(Integer, default=450, server_default="450")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PromptTemplateVersion(Base):
    """Versioned prompt templates per workspace agent."""

    __tablename__ = "ai_prompt_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AIEvalDatasetItem(Base):
    """Evaluation dataset item for grounding & regression testing of AI agents."""

    __tablename__ = "ai_eval_dataset"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    input_query: Mapped[str] = mapped_column(Text, nullable=False)
    expected_grounding_keys: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    last_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AIAgentDefinition(Base):
    """Configurable AI agent: prompt, allowed tools, provider preference, approval policy."""

    __tablename__ = "ai_agent_definitions"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_ai_agent_definition_slug"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    agent_type: Mapped[str] = mapped_column(String(50), default="custom", server_default="custom", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    system_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    tools: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    provider: Mapped[str] = mapped_column(String(30), default="auto", server_default="auto", nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    max_steps: Mapped[int] = mapped_column(Integer, default=3, server_default="3", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    created_by_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=True)


class AgentActionLog(Base):
    """Audit record for one real action an agent executed or requested."""

    __tablename__ = "ai_agent_action_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_definition_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ai_agent_definitions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    run_log_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ai_agent_run_logs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    target_entity_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    target_entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="completed", server_default="completed", nullable=False)
    request: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, nullable=True)


class AgentApproval(Base):
    """Human approval gate for an action that needs review before execution."""

    __tablename__ = "ai_agent_approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_definition_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ai_agent_definitions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    run_log_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ai_agent_run_logs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action_type: Mapped[str] = mapped_column(String(50), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending", nullable=False)
    requested_by_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    decided_by_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AITokenBudget(Base):
    """Per-tenant monthly AI token budget and usage tracker."""

    __tablename__ = "ai_token_budgets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    monthly_token_limit: Mapped[int] = mapped_column(Integer, default=500000, nullable=False)
    tokens_used_this_month: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
