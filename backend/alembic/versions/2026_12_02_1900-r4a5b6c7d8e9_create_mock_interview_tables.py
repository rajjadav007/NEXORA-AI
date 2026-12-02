"""create_mock_interview_tables

Revision ID: r4a5b6c7d8e9
Revises: q3f4a5b6c7d8
Create Date: 2026-12-02 19:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "r4a5b6c7d8e9"
down_revision: Union[str, None] = "q3f4a5b6c7d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "interview_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("resume_id", sa.Uuid(), nullable=True),
        sa.Column("job_description_id", sa.Uuid(), nullable=True),
        sa.Column("roadmap_id", sa.Uuid(), nullable=True),
        sa.Column("interview_type", sa.String(length=30), server_default="technical", nullable=False),
        sa.Column("difficulty", sa.String(length=20), server_default="intermediate", nullable=False),
        sa.Column("duration_minutes", sa.Integer(), server_default="15", nullable=False),
        sa.Column("target_role", sa.String(length=255), nullable=True),
        sa.Column("focus_topic", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="in_progress", nullable=False),
        sa.Column("current_turn_index", sa.Integer(), server_default="1", nullable=False),
        sa.Column("elapsed_seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("overall_score", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("technical_score", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("communication_score", sa.Float(), server_default="0.0", nullable=False),
        sa.Column(
            "context_snapshot",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "report_data",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_description_id"], ["job_descriptions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["roadmap_id"], ["roadmaps.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_interview_sessions_user_id"), "interview_sessions", ["user_id"], unique=False)
    op.create_index(op.f("ix_interview_sessions_resume_id"), "interview_sessions", ["resume_id"], unique=False)
    op.create_index(op.f("ix_interview_sessions_job_description_id"), "interview_sessions", ["job_description_id"], unique=False)
    op.create_index(op.f("ix_interview_sessions_roadmap_id"), "interview_sessions", ["roadmap_id"], unique=False)
    op.create_index(op.f("ix_interview_sessions_interview_type"), "interview_sessions", ["interview_type"], unique=False)
    op.create_index(op.f("ix_interview_sessions_difficulty"), "interview_sessions", ["difficulty"], unique=False)
    op.create_index(op.f("ix_interview_sessions_status"), "interview_sessions", ["status"], unique=False)

    op.create_table(
        "interview_turns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("turn_index", sa.Integer(), server_default="1", nullable=False),
        sa.Column("question_kind", sa.String(length=20), server_default="primary", nullable=False),
        sa.Column("topic", sa.String(length=255), server_default="General", nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column(
            "expected_concepts",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("answer_text", sa.Text(), nullable=True),
        sa.Column("answer_mode", sa.String(length=20), server_default="text", nullable=False),
        sa.Column("transcription_edited", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_skipped", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("time_spent_seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=True),
        sa.Column("technical_score", sa.Float(), server_default="0.0", nullable=True),
        sa.Column("communication_score", sa.Float(), server_default="0.0", nullable=True),
        sa.Column(
            "evaluation_data",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["interview_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_interview_turns_session_id"), "interview_turns", ["session_id"], unique=False)
    op.create_index(op.f("ix_interview_turns_user_id"), "interview_turns", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_interview_turns_user_id"), table_name="interview_turns")
    op.drop_index(op.f("ix_interview_turns_session_id"), table_name="interview_turns")
    op.drop_table("interview_turns")

    op.drop_index(op.f("ix_interview_sessions_status"), table_name="interview_sessions")
    op.drop_index(op.f("ix_interview_sessions_difficulty"), table_name="interview_sessions")
    op.drop_index(op.f("ix_interview_sessions_interview_type"), table_name="interview_sessions")
    op.drop_index(op.f("ix_interview_sessions_roadmap_id"), table_name="interview_sessions")
    op.drop_index(op.f("ix_interview_sessions_job_description_id"), table_name="interview_sessions")
    op.drop_index(op.f("ix_interview_sessions_resume_id"), table_name="interview_sessions")
    op.drop_index(op.f("ix_interview_sessions_user_id"), table_name="interview_sessions")
    op.drop_table("interview_sessions")
