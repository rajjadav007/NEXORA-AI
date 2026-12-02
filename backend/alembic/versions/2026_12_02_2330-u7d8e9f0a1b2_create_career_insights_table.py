"""create_career_insights_table

Revision ID: u7d8e9f0a1b2
Revises: t6c7d8e9f0a1
Create Date: 2026-12-02 23:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "u7d8e9f0a1b2"
down_revision: Union[str, None] = "t6c7d8e9f0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "career_insight_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("resume_id", sa.Uuid(), nullable=True),
        sa.Column("target_role", sa.String(length=255), nullable=True),
        sa.Column("career_goal", sa.String(length=255), nullable=True),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("context_hash", sa.String(length=64), nullable=False),
        sa.Column("overall_readiness_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column(
            "readiness_breakdown",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "recommended_paths",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "personalized_insights",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "job_market_insights",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "roadmap_recommendations",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "analysis_metadata",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_career_insight_analyses_user_id"), "career_insight_analyses", ["user_id"], unique=False)
    op.create_index(op.f("ix_career_insight_analyses_resume_id"), "career_insight_analyses", ["resume_id"], unique=False)
    op.create_index(op.f("ix_career_insight_analyses_context_hash"), "career_insight_analyses", ["context_hash"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_career_insight_analyses_context_hash"), table_name="career_insight_analyses")
    op.drop_index(op.f("ix_career_insight_analyses_resume_id"), table_name="career_insight_analyses")
    op.drop_index(op.f("ix_career_insight_analyses_user_id"), table_name="career_insight_analyses")
    op.drop_table("career_insight_analyses")
