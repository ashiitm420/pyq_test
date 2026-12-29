"""Pause a timed attempt while its browser is away (one nullable float)."""
from alembic import op
import sqlalchemy as sa

revision = 'd20a11ee0016'
down_revision = 'c3d8f2a10015'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('attempt') as batch:
        batch.add_column(sa.Column('paused_at', sa.Float(), nullable=True))


def downgrade():
    with op.batch_alter_table('attempt') as batch:
        batch.drop_column('paused_at')
