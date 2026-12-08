"""Tiny admin table for exam slots marked 'not offered' in the coverage matrix."""
from alembic import op
import sqlalchemy as sa

revision = 'c3d8f2a10015'
down_revision = 'b7c4e1d20014'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('coverage_mark',
        sa.Column('course_id', sa.Integer(), sa.ForeignKey('course.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('term_id', sa.Integer(), sa.ForeignKey('term.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('slot', sa.String(4), primary_key=True),
        sa.Column('created_at', sa.Float(), nullable=True))
    if op.get_bind().dialect.name == 'postgresql':
        op.execute('ALTER TABLE coverage_mark ENABLE ROW LEVEL SECURITY')
        op.execute('REVOKE ALL ON coverage_mark FROM PUBLIC')


def downgrade():
    op.drop_table('coverage_mark')
