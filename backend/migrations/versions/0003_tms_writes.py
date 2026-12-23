"""Durable Dellivery reattempt requests."""
from alembic import op

revision = '0003_tms_writes'
down_revision = '0002_tms'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE tms_reattempts (
        operation_id uuid PRIMARY KEY,
        tenant_id varchar(36) NOT NULL REFERENCES tenants(id),
        awb varchar(100) NOT NULL,
        attempt_date date NOT NULL,
        slot varchar(16) NOT NULL,
        status varchar(24) NOT NULL
            CHECK (status IN ('uncertain', 'verified', 'rejected', 'observed_match')),
        updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        FOREIGN KEY (tenant_id, awb) REFERENCES shipments(tenant_id, awb)
    )""")


def downgrade():
    op.drop_table('tms_reattempts')
