"""enhance_skill_gap_tables

Revision ID: m9b0c1d2e3f4
Revises: l8a9b0c1d2e3
Create Date: 2026-12-01 22:15:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'm9b0c1d2e3f4'
down_revision: Union[str, None] = 'l8a9b0c1d2e3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'skill_gap_analyses',
        sa.Column('skill_coverage_percentage', sa.Float(), server_default='0.0', nullable=False),
    )
    op.add_column(
        'skill_gap_analyses',
        sa.Column('ai_summary', sa.Text(), nullable=True),
    )
    op.add_column(
        'skill_gap_analyses',
        sa.Column(
            'learning_recommendations',
            postgresql.JSONB(astext_type=sa.Text()),
            server_default='[]',
            nullable=False,
        ),
    )
    op.add_column(
        'skill_gap_analyses',
        sa.Column(
            'ai_metadata',
            postgresql.JSONB(astext_type=sa.Text()),
            server_default='{}',
            nullable=False,
        ),
    )

    op.add_column(
        'skill_gap_items',
        sa.Column('comparison_status', sa.String(length=30), server_default='Missing', nullable=False),
    )
    op.add_column(
        'skill_gap_items',
        sa.Column('learning_recommendation', sa.Text(), nullable=True),
    )
    op.create_index(
        op.f('ix_skill_gap_items_comparison_status'),
        'skill_gap_items',
        ['comparison_status'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_skill_gap_items_comparison_status'), table_name='skill_gap_items')
    op.drop_column('skill_gap_items', 'learning_recommendation')
    op.drop_column('skill_gap_items', 'comparison_status')

    op.drop_column('skill_gap_analyses', 'ai_metadata')
    op.drop_column('skill_gap_analyses', 'learning_recommendations')
    op.drop_column('skill_gap_analyses', 'ai_summary')
    op.drop_column('skill_gap_analyses', 'skill_coverage_percentage')
