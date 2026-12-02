"""create_skill_assessment_tables

Revision ID: q3f4a5b6c7d8
Revises: p2e3f4a5b6c7
Create Date: 2026-12-02 12:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "q3f4a5b6c7d8"
down_revision: Union[str, None] = "p2e3f4a5b6c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "skill_assessments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("roadmap_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("skill_name", sa.String(length=160), nullable=False),
        sa.Column("topic", sa.String(length=255), nullable=True),
        sa.Column("career_role", sa.String(length=255), nullable=True),
        sa.Column("difficulty", sa.String(length=20), server_default="intermediate", nullable=False),
        sa.Column("question_count", sa.Integer(), server_default="5", nullable=False),
        sa.Column("duration_minutes", sa.Integer(), server_default="15", nullable=False),
        sa.Column(
            "question_types",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "questions",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "ai_metadata",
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
    op.create_index(op.f("ix_skill_assessments_user_id"), "skill_assessments", ["user_id"], unique=False)
    op.create_index(op.f("ix_skill_assessments_roadmap_id"), "skill_assessments", ["roadmap_id"], unique=False)
    op.create_index(op.f("ix_skill_assessments_skill_name"), "skill_assessments", ["skill_name"], unique=False)
    op.create_index(op.f("ix_skill_assessments_difficulty"), "skill_assessments", ["difficulty"], unique=False)

    op.create_table(
        "skill_assessment_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="in_progress", nullable=False),
        sa.Column(
            "answers",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("time_taken_seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_score", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("max_score", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("percentage", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("correct_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("incorrect_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("unanswered_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "evaluation_details",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assessment_id"], ["skill_assessments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_skill_assessment_attempts_assessment_id"), "skill_assessment_attempts", ["assessment_id"], unique=False)
    op.create_index(op.f("ix_skill_assessment_attempts_user_id"), "skill_assessment_attempts", ["user_id"], unique=False)
    op.create_index(op.f("ix_skill_assessment_attempts_status"), "skill_assessment_attempts", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_skill_assessment_attempts_status"), table_name="skill_assessment_attempts")
    op.drop_index(op.f("ix_skill_assessment_attempts_user_id"), table_name="skill_assessment_attempts")
    op.drop_index(op.f("ix_skill_assessment_attempts_assessment_id"), table_name="skill_assessment_attempts")
    op.drop_table("skill_assessment_attempts")

    op.drop_index(op.f("ix_skill_assessments_difficulty"), table_name="skill_assessments")
    op.drop_index(op.f("ix_skill_assessments_skill_name"), table_name="skill_assessments")
    op.drop_index(op.f("ix_skill_assessments_roadmap_id"), table_name="skill_assessments")
    op.drop_index(op.f("ix_skill_assessments_user_id"), table_name="skill_assessments")
    op.drop_table("skill_assessments")
