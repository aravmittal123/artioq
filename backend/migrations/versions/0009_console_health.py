"""Persist observed console integration status."""
from alembic import op

revision = '0009_console_health'
down_revision = '0008_reconciliation_jobs'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE console_health (
        component text PRIMARY KEY, status text NOT NULL, observed_at timestamptz NOT NULL
    )""")


def downgrade():
    op.drop_table('console_health')
