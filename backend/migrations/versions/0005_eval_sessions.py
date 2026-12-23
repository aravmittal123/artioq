"""Isolate persistent evaluator conversations and sealed TMS credentials."""
from alembic import op

revision = '0005_eval_sessions'
down_revision = '0004_tms_health'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE eval_sessions (
        conversation_id varchar(36) PRIMARY KEY REFERENCES conversations(id),
        credential_scope varchar(64) NOT NULL,
        external_event_id varchar(120) NOT NULL,
        sealed_key text NOT NULL,
        opening text NOT NULL,
        UNIQUE (credential_scope, external_event_id)
    )""")


def downgrade():
    op.drop_table('eval_sessions')
