"""create_learning_progress_tables

Revision ID: o1d2e3f4a5b6
Revises: n0c1d2e3f4a5
Create Date: 2026-12-01 23:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "o1d2e3f4a5b6"
down_revision: Union[str, None] = "n0c1d2e3f4a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "learning_task_progress",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("roadmap_id", sa.Uuid(), nullable=False),
        sa.Column("roadmap_item_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default="pending", nullable=False),
        sa.Column("progress_percentage", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("actual_hours", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["roadmap_id"], ["roadmaps.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["roadmap_item_id"], ["roadmap_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "roadmap_item_id", name="uq_learning_task_progress_user_item"),
    )
    op.create_index(op.f("ix_learning_task_progress_user_id"), "learning_task_progress", ["user_id"], unique=False)
    op.create_index(op.f("ix_learning_task_progress_roadmap_id"), "learning_task_progress", ["roadmap_id"], unique=False)
    op.create_index(op.f("ix_learning_task_progress_roadmap_item_id"), "learning_task_progress", ["roadmap_item_id"], unique=False)
    op.create_index(op.f("ix_learning_task_progress_status"), "learning_task_progress", ["status"], unique=False)

    op.create_table(
        "learning_study_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("roadmap_id", sa.Uuid(), nullable=False),
        sa.Column("roadmap_item_id", sa.Uuid(), nullable=False),
        sa.Column("skill_name", sa.String(length=160), nullable=False),
        sa.Column("study_date", sa.Date(), nullable=False),
        sa.Column("study_hours", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["roadmap_id"], ["roadmaps.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["roadmap_item_id"], ["roadmap_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "roadmap_item_id", "study_date", name="uq_learning_study_logs_user_item_date"),
    )
    op.create_index(op.f("ix_learning_study_logs_user_id"), "learning_study_logs", ["user_id"], unique=False)
    op.create_index(op.f("ix_learning_study_logs_roadmap_id"), "learning_study_logs", ["roadmap_id"], unique=False)
    op.create_index(op.f("ix_learning_study_logs_roadmap_item_id"), "learning_study_logs", ["roadmap_item_id"], unique=False)
    op.create_index(op.f("ix_learning_study_logs_study_date"), "learning_study_logs", ["study_date"], unique=False)

    op.create_table(
        "learning_goals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("roadmap_id", sa.Uuid(), nullable=True),
        sa.Column("daily_study_target_hours", sa.Float(), server_default="2.0", nullable=False),
        sa.Column("weekly_study_target_hours", sa.Float(), server_default="10.0", nullable=False),
        sa.Column("weekly_tasks_target", sa.Integer(), server_default="5", nullable=False),
        sa.Column("active_days_per_week_target", sa.Integer(), server_default="5", nullable=False),
        sa.Column("target_completion_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["roadmap_id"], ["roadmaps.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "roadmap_id", name="uq_learning_goals_user_roadmap"),
    )
    op.create_index(op.f("ix_learning_goals_user_id"), "learning_goals", ["user_id"], unique=False)
    op.create_index(op.f("ix_learning_goals_roadmap_id"), "learning_goals", ["roadmap_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_learning_goals_roadmap_id"), table_name="learning_goals")
    op.drop_index(op.f("ix_learning_goals_user_id"), table_name="learning_goals")
    op.drop_table("learning_goals")

    op.drop_index(op.f("ix_learning_study_logs_study_date"), table_name="learning_study_logs")
    op.drop_index(op.f("ix_learning_study_logs_roadmap_item_id"), table_name="learning_study_logs")
    op.drop_index(op.f("ix_learning_study_logs_roadmap_id"), table_name="learning_study_logs")
    op.drop_index(op.f("ix_learning_study_logs_user_id"), table_name="learning_study_logs")
    op.drop_table("learning_study_logs")

    op.drop_index(op.f("ix_learning_task_progress_status"), table_name="learning_task_progress")
    op.drop_index(op.f("ix_learning_task_progress_roadmap_item_id"), table_name="learning_task_progress")
    op.drop_index(op.f("ix_learning_task_progress_roadmap_id"), table_name="learning_task_progress")
    op.drop_index(op.f("ix_learning_task_progress_user_id"), table_name="learning_task_progress")
    op.drop_table("learning_task_progress")
