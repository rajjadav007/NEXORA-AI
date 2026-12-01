"""create_roadmap_tables

Revision ID: n0c1d2e3f4a5
Revises: m9b0c1d2e3f4
Create Date: 2026-12-01 23:10:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'n0c1d2e3f4a5'
down_revision: Union[str, None] = 'm9b0c1d2e3f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'roadmaps',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=True),
        sa.Column('resume_id', sa.Uuid(), nullable=False),
        sa.Column('job_description_id', sa.Uuid(), nullable=False),
        sa.Column('skill_gap_analysis_id', sa.Uuid(), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('career_goal', sa.String(length=255), nullable=False),
        sa.Column('current_skill_level', sa.String(length=30), server_default='intermediate', nullable=False),
        sa.Column('preferred_learning_method', sa.String(length=50), server_default='hands_on', nullable=False),
        sa.Column('daily_hours', sa.Float(), server_default='2.0', nullable=False),
        sa.Column('total_duration_weeks', sa.Integer(), server_default='4', nullable=False),
        sa.Column('estimated_total_hours', sa.Float(), server_default='0.0', nullable=False),
        sa.Column('status', sa.String(length=30), server_default='active', nullable=False),
        sa.Column('roadmap_data', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('ai_metadata', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('preferences_hash', sa.String(length=64), nullable=False),
        sa.Column('version_number', sa.Integer(), server_default='1', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['job_description_id'], ['job_descriptions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['resume_id'], ['resumes.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['skill_gap_analysis_id'], ['skill_gap_analyses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('resume_id', 'job_description_id', name='uq_roadmaps_resume_job'),
    )
    op.create_index(op.f('ix_roadmaps_user_id'), 'roadmaps', ['user_id'], unique=False)
    op.create_index(op.f('ix_roadmaps_resume_id'), 'roadmaps', ['resume_id'], unique=False)
    op.create_index(op.f('ix_roadmaps_job_description_id'), 'roadmaps', ['job_description_id'], unique=False)
    op.create_index(op.f('ix_roadmaps_skill_gap_analysis_id'), 'roadmaps', ['skill_gap_analysis_id'], unique=False)
    op.create_index(op.f('ix_roadmaps_status'), 'roadmaps', ['status'], unique=False)
    op.create_index(op.f('ix_roadmaps_preferences_hash'), 'roadmaps', ['preferences_hash'], unique=False)

    op.create_table(
        'roadmap_items',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('roadmap_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=True),
        sa.Column('week_number', sa.Integer(), server_default='1', nullable=False),
        sa.Column('day_number', sa.Integer(), nullable=True),
        sa.Column('sequence_order', sa.Integer(), server_default='0', nullable=False),
        sa.Column('skill_name', sa.String(length=160), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('item_type', sa.String(length=50), server_default='daily_task', nullable=False),
        sa.Column('priority', sa.String(length=20), server_default='Medium', nullable=False),
        sa.Column('learning_objectives', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('resource_url', sa.Text(), nullable=True),
        sa.Column('resources', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('estimated_hours', sa.Float(), server_default='1.0', nullable=False),
        sa.Column('status', sa.String(length=30), server_default='pending', nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['roadmap_id'], ['roadmaps.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_roadmap_items_roadmap_id'), 'roadmap_items', ['roadmap_id'], unique=False)
    op.create_index(op.f('ix_roadmap_items_user_id'), 'roadmap_items', ['user_id'], unique=False)
    op.create_index(op.f('ix_roadmap_items_week_number'), 'roadmap_items', ['week_number'], unique=False)
    op.create_index(op.f('ix_roadmap_items_item_type'), 'roadmap_items', ['item_type'], unique=False)
    op.create_index(op.f('ix_roadmap_items_status'), 'roadmap_items', ['status'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_roadmap_items_status'), table_name='roadmap_items')
    op.drop_index(op.f('ix_roadmap_items_item_type'), table_name='roadmap_items')
    op.drop_index(op.f('ix_roadmap_items_week_number'), table_name='roadmap_items')
    op.drop_index(op.f('ix_roadmap_items_user_id'), table_name='roadmap_items')
    op.drop_index(op.f('ix_roadmap_items_roadmap_id'), table_name='roadmap_items')
    op.drop_table('roadmap_items')

    op.drop_index(op.f('ix_roadmaps_preferences_hash'), table_name='roadmaps')
    op.drop_index(op.f('ix_roadmaps_status'), table_name='roadmaps')
    op.drop_index(op.f('ix_roadmaps_skill_gap_analysis_id'), table_name='roadmaps')
    op.drop_index(op.f('ix_roadmaps_job_description_id'), table_name='roadmaps')
    op.drop_index(op.f('ix_roadmaps_resume_id'), table_name='roadmaps')
    op.drop_index(op.f('ix_roadmaps_user_id'), table_name='roadmaps')
    op.drop_table('roadmaps')
