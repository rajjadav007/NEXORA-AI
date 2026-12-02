"""create_job_application_tables

Revision ID: s5b6c7d8e9f0
Revises: r4a5b6c7d8e9
Create Date: 2026-12-02 19:20:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "s5b6c7d8e9f0"
down_revision: Union[str, None] = "r4a5b6c7d8e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "job_applications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("job_description_id", sa.Uuid(), nullable=True),
        sa.Column("resume_id", sa.Uuid(), nullable=True),
        sa.Column("job_title", sa.String(length=255), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("job_category", sa.String(length=80), server_default="Engineering", nullable=False),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("employment_type", sa.String(length=60), nullable=True),
        sa.Column("application_url", sa.Text(), nullable=True),
        sa.Column("source_type", sa.String(length=30), server_default="manual", nullable=False),
        sa.Column("status", sa.String(length=40), server_default="interested", nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recruiter_name", sa.String(length=255), nullable=True),
        sa.Column("recruiter_email", sa.String(length=255), nullable=True),
        sa.Column("recruiter_phone", sa.String(length=80), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "documents",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_description_id"], ["job_descriptions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_applications_user_id"), "job_applications", ["user_id"], unique=False)
    op.create_index(op.f("ix_job_applications_job_description_id"), "job_applications", ["job_description_id"], unique=False)
    op.create_index(op.f("ix_job_applications_resume_id"), "job_applications", ["resume_id"], unique=False)
    op.create_index(op.f("ix_job_applications_job_title"), "job_applications", ["job_title"], unique=False)
    op.create_index(op.f("ix_job_applications_company_name"), "job_applications", ["company_name"], unique=False)
    op.create_index(op.f("ix_job_applications_job_category"), "job_applications", ["job_category"], unique=False)
    op.create_index(op.f("ix_job_applications_status"), "job_applications", ["status"], unique=False)
    op.create_index(op.f("ix_job_applications_applied_at"), "job_applications", ["applied_at"], unique=False)

    op.create_table(
        "application_status_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", sa.String(length=40), nullable=True),
        sa.Column("to_status", sa.String(length=40), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["job_applications.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_application_status_history_application_id"), "application_status_history", ["application_id"], unique=False)
    op.create_index(op.f("ix_application_status_history_user_id"), "application_status_history", ["user_id"], unique=False)

    op.create_table(
        "application_interviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("mock_interview_session_id", sa.Uuid(), nullable=True),
        sa.Column("interview_date", sa.String(length=20), nullable=False),
        sa.Column("interview_time", sa.String(length=20), nullable=True),
        sa.Column("interview_type", sa.String(length=40), server_default="technical", nullable=False),
        sa.Column("interview_round", sa.String(length=80), server_default="Round 1", nullable=False),
        sa.Column("location_or_url", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("result", sa.String(length=30), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["job_applications.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mock_interview_session_id"], ["interview_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_application_interviews_application_id"), "application_interviews", ["application_id"], unique=False)
    op.create_index(op.f("ix_application_interviews_user_id"), "application_interviews", ["user_id"], unique=False)

    op.create_table(
        "application_reminders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("reminder_type", sa.String(length=40), server_default="recruiter_follow_up", nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_completed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["job_applications.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_application_reminders_application_id"), "application_reminders", ["application_id"], unique=False)
    op.create_index(op.f("ix_application_reminders_user_id"), "application_reminders", ["user_id"], unique=False)
    op.create_index(op.f("ix_application_reminders_due_at"), "application_reminders", ["due_at"], unique=False)
    op.create_index(op.f("ix_application_reminders_is_completed"), "application_reminders", ["is_completed"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_application_reminders_is_completed"), table_name="application_reminders")
    op.drop_index(op.f("ix_application_reminders_due_at"), table_name="application_reminders")
    op.drop_index(op.f("ix_application_reminders_user_id"), table_name="application_reminders")
    op.drop_index(op.f("ix_application_reminders_application_id"), table_name="application_reminders")
    op.drop_table("application_reminders")

    op.drop_index(op.f("ix_application_interviews_user_id"), table_name="application_interviews")
    op.drop_index(op.f("ix_application_interviews_application_id"), table_name="application_interviews")
    op.drop_table("application_interviews")

    op.drop_index(op.f("ix_application_status_history_user_id"), table_name="application_status_history")
    op.drop_index(op.f("ix_application_status_history_application_id"), table_name="application_status_history")
    op.drop_table("application_status_history")

    op.drop_index(op.f("ix_job_applications_applied_at"), table_name="job_applications")
    op.drop_index(op.f("ix_job_applications_status"), table_name="job_applications")
    op.drop_index(op.f("ix_job_applications_job_category"), table_name="job_applications")
    op.drop_index(op.f("ix_job_applications_company_name"), table_name="job_applications")
    op.drop_index(op.f("ix_job_applications_job_title"), table_name="job_applications")
    op.drop_index(op.f("ix_job_applications_resume_id"), table_name="job_applications")
    op.drop_index(op.f("ix_job_applications_job_description_id"), table_name="job_applications")
    op.drop_index(op.f("ix_job_applications_user_id"), table_name="job_applications")
    op.drop_table("job_applications")
