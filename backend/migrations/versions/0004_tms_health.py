"""Persist tenant integration metrics."""
from alembic import op

revision = '0004_tms_health'
down_revision = '0003_tms_writes'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE tms_health (
        tenant_id varchar(36) PRIMARY KEY REFERENCES tenants(id),
        last_batch_success timestamptz,
        last_batch_failure timestamptz,
        requests bigint NOT NULL DEFAULT 0,
        latency_ms bigint NOT NULL DEFAULT 0,
        rate_limited bigint NOT NULL DEFAULT 0,
        server_errors bigint NOT NULL DEFAULT 0,
        retries bigint NOT NULL DEFAULT 0,
        duplicates bigint NOT NULL DEFAULT 0
    )""")


def downgrade():
    op.drop_table('tms_health')
