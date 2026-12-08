from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, JSON, DateTime, Float, ForeignKey, Integer, String, Text, true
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
