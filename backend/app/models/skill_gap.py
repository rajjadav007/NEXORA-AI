"""
SkillGapAnalysis & SkillGapItem SQLAlchemy Models
Phase 7 | Feature 40: Detailed Skill Gap Identification
"""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base


class SkillGapAnalysis(Base):
    """
    Persisted skill gap analysis summary for a (resume_id, job_description_id) pair,
    linked to the Feature #39 JobMatch result.
    """

    __tablename__ = "skill_gap_analyses"
    __table_args__ = (
        UniqueConstraint("resume_id", "job_description_id", name="uq_skill_gap_analyses_resume_job"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    resume_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_description_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("job_descriptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    match_result_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("job_matches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    summary: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )
    skill_coverage_percentage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ai_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    learning_recommendations: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=list, nullable=False
    )
    ai_metadata: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )
    analysis_version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0.0")
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user = relationship("User", backref="skill_gap_analyses")
    resume = relationship("Resume", backref="skill_gap_analyses")
    job_description = relationship("JobDescription", backref="skill_gap_analyses")
    job_match = relationship("JobMatch", backref="skill_gap_analyses")
    items: Mapped[List["SkillGapItem"]] = relationship(
        "SkillGapItem",
        back_populates="analysis",
        cascade="all, delete-orphan",
        order_by="SkillGapItem.skill_name",
    )


class SkillGapItem(Base):
    """
    Individual required skill gap record within a SkillGapAnalysis.
    Unique on (analysis_id, normalized_skill_key) to prevent duplicate skill records.
    """

    __tablename__ = "skill_gap_items"
    __table_args__ = (
        UniqueConstraint("analysis_id", "normalized_skill_key", name="uq_skill_gap_items_analysis_skill"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("skill_gap_analyses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    resume_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_description_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("job_descriptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    match_result_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("job_matches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    skill_name: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_skill_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    skill_category: Mapped[str] = mapped_column(String(100), nullable=False, default="Other")
    requirement_importance: Mapped[str] = mapped_column(String(30), nullable=False, default="Unspecified")

    candidate_proficiency: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    expected_proficiency: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)

    gap_category: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    comparison_status: Mapped[str] = mapped_column(String(30), nullable=False, default="Missing", index=True)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)

    resume_evidence: Mapped[List[str]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=list, nullable=False
    )
    job_evidence: Mapped[List[str]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=list, nullable=False
    )
    gap_explanation: Mapped[str] = mapped_column(Text, nullable=False)
    learning_recommendation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    analysis_version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0.0")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    analysis: Mapped["SkillGapAnalysis"] = relationship("SkillGapAnalysis", back_populates="items")
