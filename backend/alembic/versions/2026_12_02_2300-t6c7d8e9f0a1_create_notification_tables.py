"""create_notification_tables

Revision ID: t6c7d8e9f0a1
Revises: s5b6c7d8e9f0
Create Date: 2026-12-02 23:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "t6c7d8e9f0a1"
down_revision: Union[str, None] = "s5b6c7d8e9f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Extend Feature #46 application_reminders table
    op.add_column(
        "application_reminders",
        sa.Column("delivery_status", sa.String(length=20), server_default="scheduled", nullable=False),
    )
    op.add_column(
        "application_reminders",
        sa.Column("recurrence_rule", sa.String(length=20), server_default="none", nullable=True),
    )
    op.add_column(
        "application_reminders",
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "application_reminders",
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "application_reminders",
        sa.Column(
            "channels",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default='["in_app", "email", "push"]',
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_application_reminders_delivery_status"),
        "application_reminders",
        ["delivery_status"],
        unique=False,
    )

    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("in_app_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("email_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("push_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("interview_reminders_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("application_reminders_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("learning_reminders_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("assessment_reminders_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("career_updates_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("reminder_frequency", sa.String(length=30), server_default="immediate", nullable=False),
        sa.Column("preferred_notification_time", sa.String(length=10), server_default="09:00", nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
        sa.Column("override_email", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(op.f("ix_notification_preferences_user_id"), "notification_preferences", ["user_id"], unique=True)

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=40), server_default="system", nullable=False),
        sa.Column("notification_type", sa.String(length=60), server_default="career_update", nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("action_url", sa.String(length=500), nullable=True),
        sa.Column("is_read", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_type", sa.String(length=60), nullable=True),
        sa.Column("source_id", sa.String(length=100), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_notifications_user_id"), "notifications", ["user_id"], unique=False)
    op.create_index(op.f("ix_notifications_category"), "notifications", ["category"], unique=False)
    op.create_index(op.f("ix_notifications_is_read"), "notifications", ["is_read"], unique=False)
    op.create_index(op.f("ix_notifications_created_at"), "notifications", ["created_at"], unique=False)

    op.create_table(
        "push_subscriptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("p256dh", sa.String(length=255), nullable=False),
        sa.Column("auth", sa.String(length=255), nullable=False),
        sa.Column("user_agent", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "endpoint", name="uq_push_subscriptions_user_endpoint"),
    )
    op.create_index(op.f("ix_push_subscriptions_user_id"), "push_subscriptions", ["user_id"], unique=False)
    op.create_index(op.f("ix_push_subscriptions_is_active"), "push_subscriptions", ["is_active"], unique=False)

    op.create_table(
        "scheduled_reminders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=40), server_default="learning", nullable=False),
        sa.Column("reminder_type", sa.String(length=60), server_default="learning_reminder", nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("action_url", sa.String(length=500), nullable=True),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
        sa.Column("recurrence_rule", sa.String(length=20), server_default="none", nullable=False),
        sa.Column(
            "channels",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default='["in_app", "email", "push"]',
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), server_default="scheduled", nullable=False),
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_type", sa.String(length=60), nullable=True),
        sa.Column("source_id", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_scheduled_reminders_user_id"), "scheduled_reminders", ["user_id"], unique=False)
    op.create_index(op.f("ix_scheduled_reminders_scheduled_for"), "scheduled_reminders", ["scheduled_for"], unique=False)
    op.create_index(op.f("ix_scheduled_reminders_status"), "scheduled_reminders", ["status"], unique=False)

    op.create_table(
        "notification_delivery_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("notification_id", sa.Uuid(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("notification_type", sa.String(length=60), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column(
            "provider_response",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["notification_id"], ["notifications.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index(op.f("ix_notification_delivery_logs_notification_id"), "notification_delivery_logs", ["notification_id"], unique=False)
    op.create_index(op.f("ix_notification_delivery_logs_user_id"), "notification_delivery_logs", ["user_id"], unique=False)
    op.create_index(op.f("ix_notification_delivery_logs_channel"), "notification_delivery_logs", ["channel"], unique=False)
    op.create_index(op.f("ix_notification_delivery_logs_idempotency_key"), "notification_delivery_logs", ["idempotency_key"], unique=True)
    op.create_index(op.f("ix_notification_delivery_logs_status"), "notification_delivery_logs", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_notification_delivery_logs_status"), table_name="notification_delivery_logs")
    op.drop_index(op.f("ix_notification_delivery_logs_idempotency_key"), table_name="notification_delivery_logs")
    op.drop_index(op.f("ix_notification_delivery_logs_channel"), table_name="notification_delivery_logs")
    op.drop_index(op.f("ix_notification_delivery_logs_user_id"), table_name="notification_delivery_logs")
    op.drop_index(op.f("ix_notification_delivery_logs_notification_id"), table_name="notification_delivery_logs")
    op.drop_table("notification_delivery_logs")

    op.drop_index(op.f("ix_scheduled_reminders_status"), table_name="scheduled_reminders")
    op.drop_index(op.f("ix_scheduled_reminders_scheduled_for"), table_name="scheduled_reminders")
    op.drop_index(op.f("ix_scheduled_reminders_user_id"), table_name="scheduled_reminders")
    op.drop_table("scheduled_reminders")

    op.drop_index(op.f("ix_push_subscriptions_is_active"), table_name="push_subscriptions")
    op.drop_index(op.f("ix_push_subscriptions_user_id"), table_name="push_subscriptions")
    op.drop_table("push_subscriptions")

    op.drop_index(op.f("ix_notifications_created_at"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_is_read"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_category"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_user_id"), table_name="notifications")
    op.drop_table("notifications")

    op.drop_index(op.f("ix_notification_preferences_user_id"), table_name="notification_preferences")
    op.drop_table("notification_preferences")

    op.drop_index(op.f("ix_application_reminders_delivery_status"), table_name="application_reminders")
    op.drop_column("application_reminders", "channels")
    op.drop_column("application_reminders", "retry_count")
    op.drop_column("application_reminders", "last_sent_at")
    op.drop_column("application_reminders", "recurrence_rule")
    op.drop_column("application_reminders", "delivery_status")
