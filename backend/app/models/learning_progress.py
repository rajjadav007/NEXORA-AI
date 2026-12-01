"""
Learning Progress, Study Logs, and Learning Goals SQLAlchemy Models
Phase 7 | Feature 42: Learning Progress Tracking & Performance Analytics
"""

import uuid
from datetime import date, datetime
from typing import Optional
from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship
from app.database.base import Base


class LearningTaskProgress(Base):
    """
    Persistent per-task progress tracking linked 1-to-1 with a Feature #41 RoadmapItem.
    Stores completion status, percentage, actual study hours, personal notes, and dates.
    Unique on (user_id, roadmap_item_id) to prevent duplicate progress records.
    """

    __tablename__ = "learning_task_progress"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "roadmap_item_id",
            name="uq_learning_task_progress_user_item",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    roadmap_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("roadmaps.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    roadmap_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("roadmap_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending", index=True)
    progress_percentage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    actual_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_activity_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user = relationship(
        "User",
        backref=backref("learning_task_progress", cascade="all, delete-orphan", passive_deletes=True),
    )
    roadmap = relationship(
        "Roadmap",
        backref=backref("task_progress_records", cascade="all, delete-orphan", passive_deletes=True),
    )
    roadmap_item = relationship(
        "RoadmapItem",
        backref=backref("task_progress", cascade="all, delete-orphan", passive_deletes=True),
    )


class LearningStudyLog(Base):
    """
    Daily study duration log per roadmap item and date.
    Powers daily/weekly/monthly time analytics and the learning activity calendar.
    Unique on (user_id, roadmap_item_id, study_date) to prevent duplicate daily rows.
    """

    __tablename__ = "learning_study_logs"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "roadmap_item_id",
            "study_date",
            name="uq_learning_study_logs_user_item_date",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    roadmap_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("roadmaps.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    roadmap_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("roadmap_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    skill_name: Mapped[str] = mapped_column(String(160), nullable=False)
    study_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    study_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user = relationship(
        "User",
        backref=backref("learning_study_logs", cascade="all, delete-orphan", passive_deletes=True),
    )
    roadmap = relationship(
        "Roadmap",
        backref=backref("study_logs", cascade="all, delete-orphan", passive_deletes=True),
    )
    roadmap_item = relationship(
        "RoadmapItem",
        backref=backref("study_logs", cascade="all, delete-orphan", passive_deletes=True),
    )


class LearningGoal(Base):
    """
    User daily and weekly learning targets, scoped optionally to a specific roadmap
    or user-wide default when roadmap_id is NULL.
    """

    __tablename__ = "learning_goals"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "roadmap_id",
            name="uq_learning_goals_user_roadmap",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    roadmap_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("roadmaps.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    daily_study_target_hours: Mapped[float] = mapped_column(Float, nullable=False, default=2.0)
    weekly_study_target_hours: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)
    weekly_tasks_target: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    active_days_per_week_target: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    target_completion_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user = relationship(
        "User",
        backref=backref("learning_goals", cascade="all, delete-orphan", passive_deletes=True),
    )
    roadmap = relationship(
        "Roadmap",
        backref=backref("learning_goals", cascade="all, delete-orphan", passive_deletes=True),
    )
