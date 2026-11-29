"""create_skill_gap_tables

Revision ID: l8a9b0c1d2e3
Revises: k7f8a9b0c1d2
Create Date: 2026-11-29 14:40:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'l8a9b0c1d2e3'
down_revision: Union[str, None] = 'k7f8a9b0c1d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'skill_gap_analyses',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=True),
        sa.Column('resume_id', sa.Uuid(), nullable=False),
        sa.Column('job_description_id', sa.Uuid(), nullable=False),
        sa.Column('match_result_id', sa.Uuid(), nullable=False),
        sa.Column('summary', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('analysis_version', sa.String(length=20), server_default='1.0.0', nullable=False),
        sa.Column('version_number', sa.Integer(), server_default='1', nullable=False),
        sa.Column('input_hash', sa.String(length=64), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['job_description_id'], ['job_descriptions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['match_result_id'], ['job_matches.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['resume_id'], ['resumes.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('resume_id', 'job_description_id', name='uq_skill_gap_analyses_resume_job'),
    )
    op.create_index(op.f('ix_skill_gap_analyses_user_id'), 'skill_gap_analyses', ['user_id'], unique=False)
    op.create_index(op.f('ix_skill_gap_analyses_resume_id'), 'skill_gap_analyses', ['resume_id'], unique=False)
    op.create_index(op.f('ix_skill_gap_analyses_job_description_id'), 'skill_gap_analyses', ['job_description_id'], unique=False)
    op.create_index(op.f('ix_skill_gap_analyses_match_result_id'), 'skill_gap_analyses', ['match_result_id'], unique=False)
    op.create_index(op.f('ix_skill_gap_analyses_input_hash'), 'skill_gap_analyses', ['input_hash'], unique=False)

    op.create_table(
        'skill_gap_items',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('analysis_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=True),
        sa.Column('resume_id', sa.Uuid(), nullable=False),
        sa.Column('job_description_id', sa.Uuid(), nullable=False),
        sa.Column('match_result_id', sa.Uuid(), nullable=False),
        sa.Column('skill_name', sa.String(length=160), nullable=False),
        sa.Column('normalized_skill_key', sa.String(length=160), nullable=False),
        sa.Column('skill_category', sa.String(length=100), server_default='Other', nullable=False),
        sa.Column('requirement_importance', sa.String(length=30), server_default='Unspecified', nullable=False),
        sa.Column('candidate_proficiency', sa.String(length=30), nullable=True),
        sa.Column('expected_proficiency', sa.String(length=30), nullable=True),
        sa.Column('gap_category', sa.String(length=40), nullable=False),
        sa.Column('priority', sa.String(length=20), nullable=False),
        sa.Column('confidence', sa.Float(), server_default='0.5', nullable=False),
        sa.Column('resume_evidence', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('job_evidence', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('gap_explanation', sa.Text(), nullable=False),
        sa.Column('analysis_version', sa.String(length=20), server_default='1.0.0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['analysis_id'], ['skill_gap_analyses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['job_description_id'], ['job_descriptions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['match_result_id'], ['job_matches.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['resume_id'], ['resumes.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('analysis_id', 'normalized_skill_key', name='uq_skill_gap_items_analysis_skill'),
    )
    op.create_index(op.f('ix_skill_gap_items_analysis_id'), 'skill_gap_items', ['analysis_id'], unique=False)
    op.create_index(op.f('ix_skill_gap_items_user_id'), 'skill_gap_items', ['user_id'], unique=False)
    op.create_index(op.f('ix_skill_gap_items_resume_id'), 'skill_gap_items', ['resume_id'], unique=False)
    op.create_index(op.f('ix_skill_gap_items_job_description_id'), 'skill_gap_items', ['job_description_id'], unique=False)
    op.create_index(op.f('ix_skill_gap_items_match_result_id'), 'skill_gap_items', ['match_result_id'], unique=False)
    op.create_index(op.f('ix_skill_gap_items_normalized_skill_key'), 'skill_gap_items', ['normalized_skill_key'], unique=False)
    op.create_index(op.f('ix_skill_gap_items_gap_category'), 'skill_gap_items', ['gap_category'], unique=False)
    op.create_index(op.f('ix_skill_gap_items_priority'), 'skill_gap_items', ['priority'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_skill_gap_items_priority'), table_name='skill_gap_items')
    op.drop_index(op.f('ix_skill_gap_items_gap_category'), table_name='skill_gap_items')
    op.drop_index(op.f('ix_skill_gap_items_normalized_skill_key'), table_name='skill_gap_items')
    op.drop_index(op.f('ix_skill_gap_items_match_result_id'), table_name='skill_gap_items')
    op.drop_index(op.f('ix_skill_gap_items_job_description_id'), table_name='skill_gap_items')
    op.drop_index(op.f('ix_skill_gap_items_resume_id'), table_name='skill_gap_items')
    op.drop_index(op.f('ix_skill_gap_items_user_id'), table_name='skill_gap_items')
    op.drop_index(op.f('ix_skill_gap_items_analysis_id'), table_name='skill_gap_items')
    op.drop_table('skill_gap_items')

    op.drop_index(op.f('ix_skill_gap_analyses_input_hash'), table_name='skill_gap_analyses')
    op.drop_index(op.f('ix_skill_gap_analyses_match_result_id'), table_name='skill_gap_analyses')
    op.drop_index(op.f('ix_skill_gap_analyses_job_description_id'), table_name='skill_gap_analyses')
    op.drop_index(op.f('ix_skill_gap_analyses_resume_id'), table_name='skill_gap_analyses')
    op.drop_index(op.f('ix_skill_gap_analyses_user_id'), table_name='skill_gap_analyses')
    op.drop_table('skill_gap_analyses')
