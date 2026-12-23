"""Shared TMS quotas and resumable synchronization."""
from alembic import op

revision = '0002_tms'
down_revision = '0001_initial'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE tms_quota (
        scope varchar(64) PRIMARY KEY, cooldown timestamptz NOT NULL DEFAULT '-infinity'
    )""")
    op.execute("""CREATE TABLE tms_reservations (
        scope varchar(64) NOT NULL REFERENCES tms_quota(scope),
        reserved_at timestamptz NOT NULL
    )""")
    op.execute('CREATE INDEX ix_tms_reservations_window ON tms_reservations(scope, reserved_at)')
    op.execute("""CREATE TABLE tms_checkpoints (
        tenant_id varchar(36) PRIMARY KEY REFERENCES tenants(id),
        next_page integer NOT NULL DEFAULT 1 CHECK (next_page >= 1),
        last_success timestamptz
    )""")


def downgrade():
    for table in ('tms_checkpoints', 'tms_reservations', 'tms_quota'):
        op.drop_table(table)
