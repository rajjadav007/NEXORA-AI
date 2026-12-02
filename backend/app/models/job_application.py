"""
Job Application Tracking & Management SQLAlchemy Models
Phase 7 | Feature 46: AI-Powered Job Application Tracking & Management
"""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    Boolean,
    DateTime,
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


class JobApplication(Base):
    """
    Persistent job application record linked optionally to a Nexora JobDescription
    and Resume, with full company/recruiter metadata and status tracking.
    """

    __tablename__ = "job_applications"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_description_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("job_descriptions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    resume_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("resumes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    job_title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    job_category: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Engineering", index=True
    )
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    employment_type: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    application_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(30), nullable=False, default="manual"
    )  # nexora_job | manual

    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="interested", index=True
    )
    applied_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    deadline_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    recruiter_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recruiter_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recruiter_phone: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    documents: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=list, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user = relationship(
        "User",
        backref=backref("job_applications", cascade="all, delete-orphan", passive_deletes=True),
    )
    status_history: Mapped[List["ApplicationStatusHistory"]] = relationship(
        "ApplicationStatusHistory",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationStatusHistory.changed_at.desc()",
    )
    interviews: Mapped[List["ApplicationInterview"]] = relationship(
        "ApplicationInterview",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationInterview.created_at.desc()",
    )
    reminders: Mapped[List["ApplicationReminder"]] = relationship(
        "ApplicationReminder",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationReminder.due_at.asc()",
    )


class ApplicationStatusHistory(Base):
    """Timestamped audit trail of status transitions for a JobApplication."""

    __tablename__ = "application_status_history"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("job_applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    from_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    to_status: Mapped[str] = mapped_column(String(40), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    application: Mapped["JobApplication"] = relationship(
        "JobApplication", back_populates="status_history"
    )


class ApplicationInterview(Base):
    """Scheduled or completed interview round for a JobApplication."""

    __tablename__ = "application_interviews"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("job_applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    mock_interview_session_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("interview_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )

    interview_date: Mapped[str] = mapped_column(String(20), nullable=False)
    interview_time: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    interview_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="technical"
    )
    interview_round: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Round 1"
    )
    location_or_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    result: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending"
    )  # pending | passed | failed | rescheduled | cancelled

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    application: Mapped["JobApplication"] = relationship(
        "JobApplication", back_populates="interviews"
    )


class ApplicationReminder(Base):
    """Persisted in-app follow-up or deadline reminder for a JobApplication."""

    __tablename__ = "application_reminders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("job_applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    reminder_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="recruiter_follow_up"
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    is_completed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Feature #47 delivery & recurrence extensions
    delivery_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="scheduled", index=True
    )  # scheduled | sent | failed | cancelled
    recurrence_rule: Mapped[Optional[str]] = mapped_column(
        String(20), nullable=True, default="none"
    )  # none | daily | weekly | monthly
    last_sent_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    channels: Mapped[List[str]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"),
        default=lambda: ["in_app", "email", "push"],
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    application: Mapped["JobApplication"] = relationship(
        "JobApplication", back_populates="reminders"
    )
