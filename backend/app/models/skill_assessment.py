"""
Skill Assessment & Attempt SQLAlchemy Models
Phase 7 | Feature 44: AI-Generated Quizzes & Skill Assessment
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
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship
from app.database.base import Base


class SkillAssessment(Base):
    """
    Persistent AI-generated skill assessment containing structured questions
    (MCQ, True/False, Short Answer, Coding) scoped to a user and optional roadmap.
    """

    __tablename__ = "skill_assessments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    roadmap_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("roadmaps.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    skill_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    topic: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    career_role: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False, default="intermediate", index=True)
    question_count: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)

    question_types: Mapped[List[str]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=list, nullable=False
    )
    questions: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=list, nullable=False
    )
    ai_metadata: Mapped[Dict[str, Any]] = mapped_column(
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
        backref=backref("skill_assessments", cascade="all, delete-orphan", passive_deletes=True),
    )
    roadmap = relationship(
        "Roadmap",
        backref=backref("skill_assessments", passive_deletes=True),
    )
    attempts: Mapped[List["SkillAssessmentAttempt"]] = relationship(
        "SkillAssessmentAttempt",
        back_populates="assessment",
        cascade="all, delete-orphan",
        order_by="SkillAssessmentAttempt.created_at.desc()",
    )


class SkillAssessmentAttempt(Base):
    """
    Persistent user attempt on a SkillAssessment.
    Supports incremental progress saving (refresh recovery), retake history,
    and duplicate-submission prevention.
    """

    __tablename__ = "skill_assessment_attempts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("skill_assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="in_progress", index=True)
    answers: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    time_taken_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    total_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    percentage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    incorrect_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unanswered_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    evaluation_details: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    assessment: Mapped["SkillAssessment"] = relationship(
        "SkillAssessment", back_populates="attempts"
    )
    user = relationship(
        "User",
        backref=backref("skill_assessment_attempts", cascade="all, delete-orphan", passive_deletes=True),
    )
