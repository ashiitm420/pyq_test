"""Pointer columns for optional R2-hosted step-by-step solution diagrams."""
from alembic import op
import sqlalchemy as sa

revision = 'b7c4e1d20014'
down_revision = 'a913fd807003'
branch_labels = None
depends_on = None


def upgrade():
    # Nullable columns with no default: metadata-only change on PostgreSQL,
    # no table rewrite and no extra data in existing rows.
    op.add_column('ai_solution', sa.Column('visual_path', sa.String(120), nullable=True))
    op.add_column('ai_solution', sa.Column('visual_steps', sa.SmallInteger(), nullable=True))


def downgrade():
    op.drop_column('ai_solution', 'visual_steps')
    op.drop_column('ai_solution', 'visual_path')
