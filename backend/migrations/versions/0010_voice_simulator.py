"""Persist simulator call scheduling and lifecycle evidence."""
from alembic import op

revision = '0010_voice_simulator'
down_revision = '0009_console_health'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE voice_calls (
        id varchar(36) PRIMARY KEY, tenant_id varchar(36) NOT NULL REFERENCES tenants(id),
        conversation_id varchar(36) NOT NULL UNIQUE REFERENCES conversations(id),
        authorized_by varchar(36) NOT NULL REFERENCES users(id), status varchar(24) NOT NULL,
        created_at timestamptz NOT NULL, scheduled_at timestamptz NOT NULL,
        answered_at timestamptz, ended_at timestamptz,
        presented_proposal_id varchar(36) REFERENCES proposals(id),
        CHECK (status IN ('scheduled','accepted','ringing','answered','active',
                          'completed','no_answer','busy','failed','cancelled','blocked'))
    )""")
    op.execute("CREATE INDEX ix_voice_calls_tenant_id ON voice_calls(tenant_id)")
    op.execute("""CREATE TABLE voice_call_events (
        id varchar(36) PRIMARY KEY, call_id varchar(36) NOT NULL REFERENCES voice_calls(id) ON DELETE CASCADE,
        event_key varchar(64) NOT NULL, kind varchar(32) NOT NULL, created_at timestamptz NOT NULL,
        UNIQUE(call_id, event_key)
    )""")
    op.execute("CREATE INDEX ix_voice_call_events_call_id ON voice_call_events(call_id)")


def downgrade():
    op.drop_table('voice_call_events')
    op.drop_table('voice_calls')
