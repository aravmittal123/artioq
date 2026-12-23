"""Schedule verification of operations already uncertain at upgrade time."""
from alembic import op

revision = '0008_reconciliation_jobs'
down_revision = '0007_write_integrity'
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint('ck_tms_operation_status', 'tms_operations', type_='check')
    op.create_check_constraint('ck_tms_operation_status', 'tms_operations',
                               "status IN ('pending','uncertain','verified','rejected','observed_match')")
    for table, column, ledger in (
        ('tms_reattempts', 'operation_id', 'reattempt'), ('tms_operations', 'proposal_id', 'action'),
    ):
        op.execute(f"""INSERT INTO jobs(id,tenant_id,kind,idempotency_key,payload,due_at,status,attempts)
            SELECT gen_random_uuid()::text, tenant_id, 'tms_reconcile',
                   'reconcile:{ledger}:' || {column}::text,
                   json_build_object('ledger','{ledger}','operation_id',{column}::text),
                   clock_timestamp()+interval '1 minute','pending',0
            FROM {table} WHERE status='uncertain'
            ON CONFLICT (tenant_id,idempotency_key) DO NOTHING""")


def downgrade():
    op.execute("DELETE FROM jobs WHERE kind='tms_reconcile'")
    op.execute("UPDATE tms_operations SET status='uncertain' WHERE status='observed_match'")
    op.drop_constraint('ck_tms_operation_status', 'tms_operations', type_='check')
    op.create_check_constraint('ck_tms_operation_status', 'tms_operations',
                               "status IN ('pending','uncertain','verified','rejected')")
