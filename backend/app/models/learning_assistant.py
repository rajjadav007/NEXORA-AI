"""
Learning Assistant Conversation & Message SQLAlchemy Models
Phase 7 | Feature 43: AI Learning Assistant & Personalized Doubt Solver
"""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    JSON,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship
from app.database.base import Base


class LearningConversation(Base):
    """
    Persistent AI learning tutor conversation belonging to a user,
    optionally scoped to a personalized roadmap from Feature #41.
    """

    __tablename__ = "learning_conversations"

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

    title: Mapped[str] = mapped_column(String(255), nullable=False, default="New Learning Session")
    mode: Mapped[str] = mapped_column(String(30), nullable=False, default="explain", index=True)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False, default="intermediate")
    current_topic: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    context_snapshot: Mapped[Dict[str, Any]] = mapped_column(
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
        backref=backref("learning_conversations", cascade="all, delete-orphan", passive_deletes=True),
    )
    roadmap = relationship(
        "Roadmap",
        backref=backref("learning_conversations", passive_deletes=True),
    )
    messages: Mapped[List["LearningMessage"]] = relationship(
        "LearningMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="LearningMessage.created_at",
    )


class LearningMessage(Base):
    """
    Individual message in a learning conversation, supporting saved explanations
    and bookmarked answers with direct user_id isolation.
    """

    __tablename__ = "learning_messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("learning_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # user | assistant
    mode: Mapped[str] = mapped_column(String(30), nullable=False, default="explain")
    content: Mapped[str] = mapped_column(Text, nullable=False)

    is_bookmarked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_saved_explanation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    saved_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    message_metadata: Mapped[Dict[str, Any]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    conversation: Mapped["LearningConversation"] = relationship(
        "LearningConversation", back_populates="messages"
    )
    user = relationship(
        "User",
        backref=backref("learning_messages", cascade="all, delete-orphan", passive_deletes=True),
    )
