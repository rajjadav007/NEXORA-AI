"""
Mock Interview Session & Turn SQLAlchemy Models
Phase 7 | Feature 45: AI Interview Preparation & Mock Interview System
"""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship
from app.database.base import Base


class InterviewSession(Base):
    """
    Persistent AI mock interview session scoped to a user with optional
    resume, job description, and roadmap context.
    """

    __tablename__ = "interview_sessions"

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
    job_description_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("job_descriptions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    roadmap_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("roadmaps.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    interview_type: Mapped[str] = mapped_column(
        String(30), nullable=False, default="technical", index=True
    )  # technical | hr | job_specific | project
    difficulty: Mapped[str] = mapped_column(
        String(20), nullable=False, default="intermediate", index=True
    )  # beginner | intermediate | advanced
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    target_role: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    focus_topic: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="in_progress", index=True
    )  # in_progress | completed
    current_turn_index: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    elapsed_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    overall_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    technical_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    communication_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    context_snapshot: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )
    report_data: Mapped[Dict[str, Any]] = mapped_column(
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
        backref=backref("interview_sessions", cascade="all, delete-orphan", passive_deletes=True),
    )
    turns: Mapped[List["InterviewTurn"]] = relationship(
        "InterviewTurn",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="InterviewTurn.turn_index.asc()",
    )


class InterviewTurn(Base):
    """
    Individual question/answer/evaluation turn within an InterviewSession.
    Supports dynamic primary and follow-up questions, text/voice modes,
    skipping, and structured AI evaluation.
    """

    __tablename__ = "interview_turns"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("interview_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    turn_index: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    question_kind: Mapped[str] = mapped_column(
        String(20), nullable=False, default="primary"
    )  # primary | follow_up
    topic: Mapped[str] = mapped_column(String(255), nullable=False, default="General")
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    expected_concepts: Mapped[List[str]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=list, nullable=False
    )

    answer_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    answer_mode: Mapped[str] = mapped_column(
        String(20), nullable=False, default="text"
    )  # text | voice
    transcription_edited: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    is_skipped: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    time_spent_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    overall_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    technical_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    communication_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evaluation_data: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )

    answered_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped["InterviewSession"] = relationship(
        "InterviewSession", back_populates="turns"
    )
