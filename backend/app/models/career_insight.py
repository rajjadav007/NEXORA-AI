"""
AI Career Insights & Personalized Career Recommendations SQLAlchemy Model
Phase 7 | Feature 48: AI Career Insights & Personalized Career Recommendations
"""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship

from app.database.base import Base


class CareerInsightAnalysis(Base):
    """
    Persisted career intelligence analysis scoped to a user (and optional primary resume).
    Stores deterministic readiness scoring, career path recommendations, personalized
    insights, DB-backed job market observations, and roadmap-integrated next actions.
    """

    __tablename__ = "career_insight_analyses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    resume_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("resumes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    target_role: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    career_goal: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    context_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    overall_readiness_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    readiness_breakdown: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )
    recommended_paths: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=list, nullable=False
    )
    personalized_insights: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )
    job_market_insights: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )
    roadmap_recommendations: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )
    analysis_metadata: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user = relationship(
        "User",
        backref=backref("career_insight_analyses", cascade="all, delete-orphan", passive_deletes=True),
    )
    resume = relationship(
        "Resume",
        backref=backref("career_insight_analyses", passive_deletes=True),
    )
