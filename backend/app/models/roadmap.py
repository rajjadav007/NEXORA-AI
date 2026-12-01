"""
Roadmap & RoadmapItem SQLAlchemy Models
Phase 7 | Feature 41: Personalized Skill Development Roadmap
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


class Roadmap(Base):
    """
    Persisted personalized skill development roadmap generated from a candidate's
    resume, job requirements, and Feature #40 skill gap analysis.
    Unique on (resume_id, job_description_id) to prevent unnecessary duplicate roadmaps.
    """

    __tablename__ = "roadmaps"
    __table_args__ = (
        UniqueConstraint("resume_id", "job_description_id", name="uq_roadmaps_resume_job"),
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
    skill_gap_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("skill_gap_analyses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    career_goal: Mapped[str] = mapped_column(String(255), nullable=False)
    current_skill_level: Mapped[str] = mapped_column(String(30), nullable=False, default="intermediate")
    preferred_learning_method: Mapped[str] = mapped_column(String(50), nullable=False, default="hands_on")
    daily_hours: Mapped[float] = mapped_column(Float, nullable=False, default=2.0)
    total_duration_weeks: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    estimated_total_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active", index=True)

    roadmap_data: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )
    ai_metadata: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )
    preferences_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user = relationship("User", backref="roadmaps")
    resume = relationship("Resume", backref="roadmaps")
    job_description = relationship("JobDescription", backref="roadmaps")
    skill_gap_analysis = relationship("SkillGapAnalysis", backref="roadmaps")
    items: Mapped[List["RoadmapItem"]] = relationship(
        "RoadmapItem",
        back_populates="roadmap",
        cascade="all, delete-orphan",
        order_by="RoadmapItem.sequence_order",
    )


class RoadmapItem(Base):
    """
    Individual daily task, practical exercise, mini-project, or final portfolio project
    within a personalized roadmap, with persistent completion tracking.
    """

    __tablename__ = "roadmap_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    roadmap_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("roadmaps.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    week_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1, index=True)
    day_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sequence_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    skill_name: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    item_type: Mapped[str] = mapped_column(String(50), nullable=False, default="daily_task", index=True)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="Medium")

    learning_objectives: Mapped[List[str]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=list, nullable=False
    )
    resource_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resources: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=list, nullable=False
    )
    estimated_hours: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending", index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    roadmap: Mapped["Roadmap"] = relationship("Roadmap", back_populates="items")
