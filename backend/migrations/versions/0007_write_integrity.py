"""Enforce tenant ownership and status on generic TMS operations."""
from alembic import op
from sqlalchemy import text

revision = '0007_write_integrity'
down_revision = '0006_recovery_slots'
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint('uq_proposals_tenant_id_id', 'proposals', ['tenant_id', 'id'])
    op.create_foreign_key('fk_tms_operation_tenant_proposal', 'tms_operations', 'proposals',
                          ['tenant_id', 'proposal_id'], ['tenant_id', 'id'])
    op.create_check_constraint('ck_tms_operation_status', 'tms_operations',
                               "status IN ('pending','uncertain','verified','rejected')")
    op.create_index('ix_tms_reattempts_uncertain_shipment', 'tms_reattempts', ['tenant_id', 'awb'],
                    postgresql_where=text("status = 'uncertain'"))


def downgrade():
    op.drop_index('ix_tms_reattempts_uncertain_shipment', table_name='tms_reattempts')
    op.drop_constraint('ck_tms_operation_status', 'tms_operations', type_='check')
    op.drop_constraint('fk_tms_operation_tenant_proposal', 'tms_operations', type_='foreignkey')
    op.drop_constraint('uq_proposals_tenant_id_id', 'proposals', type_='unique')
