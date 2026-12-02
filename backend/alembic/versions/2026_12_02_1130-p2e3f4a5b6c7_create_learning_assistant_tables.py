"""create_learning_assistant_tables

Revision ID: p2e3f4a5b6c7
Revises: o1d2e3f4a5b6
Create Date: 2026-12-02 11:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "p2e3f4a5b6c7"
down_revision: Union[str, None] = "o1d2e3f4a5b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "learning_conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("roadmap_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=255), server_default="New Learning Session", nullable=False),
        sa.Column("mode", sa.String(length=30), server_default="explain", nullable=False),
        sa.Column("difficulty", sa.String(length=20), server_default="intermediate", nullable=False),
        sa.Column("current_topic", sa.String(length=255), nullable=True),
        sa.Column(
            "context_snapshot",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["roadmap_id"], ["roadmaps.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_learning_conversations_user_id"), "learning_conversations", ["user_id"], unique=False)
    op.create_index(op.f("ix_learning_conversations_roadmap_id"), "learning_conversations", ["roadmap_id"], unique=False)
    op.create_index(op.f("ix_learning_conversations_mode"), "learning_conversations", ["mode"], unique=False)

    op.create_table(
        "learning_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("mode", sa.String(length=30), server_default="explain", nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("is_bookmarked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_saved_explanation", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("saved_title", sa.String(length=255), nullable=True),
        sa.Column(
            "message_metadata",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["learning_conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_learning_messages_conversation_id"), "learning_messages", ["conversation_id"], unique=False)
    op.create_index(op.f("ix_learning_messages_user_id"), "learning_messages", ["user_id"], unique=False)
    op.create_index(op.f("ix_learning_messages_role"), "learning_messages", ["role"], unique=False)
    op.create_index(op.f("ix_learning_messages_is_bookmarked"), "learning_messages", ["is_bookmarked"], unique=False)
    op.create_index(
        op.f("ix_learning_messages_is_saved_explanation"),
        "learning_messages",
        ["is_saved_explanation"],
        unique=False,
    )
    op.create_index(op.f("ix_learning_messages_created_at"), "learning_messages", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_learning_messages_created_at"), table_name="learning_messages")
    op.drop_index(op.f("ix_learning_messages_is_saved_explanation"), table_name="learning_messages")
    op.drop_index(op.f("ix_learning_messages_is_bookmarked"), table_name="learning_messages")
    op.drop_index(op.f("ix_learning_messages_role"), table_name="learning_messages")
    op.drop_index(op.f("ix_learning_messages_user_id"), table_name="learning_messages")
    op.drop_index(op.f("ix_learning_messages_conversation_id"), table_name="learning_messages")
    op.drop_table("learning_messages")

    op.drop_index(op.f("ix_learning_conversations_mode"), table_name="learning_conversations")
    op.drop_index(op.f("ix_learning_conversations_roadmap_id"), table_name="learning_conversations")
    op.drop_index(op.f("ix_learning_conversations_user_id"), table_name="learning_conversations")
    op.drop_table("learning_conversations")
