"""Extend voice calls for genuine provider calls and prepaid credit reservation."""
from alembic import op
from sqlalchemy import text

revision = '0011_voice_live'
down_revision = '0010_voice_simulator'
branch_labels = None
depends_on = None

STATES = ("'scheduled','accepted','ringing','answered','active','completed','no_answer','busy',"
          "'failed','cancelled','blocked'")
LIVE_STATES = STATES + ",'dispatching','dispatch_uncertain','ending','reconciliation_required'"
COLUMNS = {
    'mode': "varchar(12) NOT NULL DEFAULT 'simulator'", 'attempt_number': 'integer NOT NULL DEFAULT 1',
    'provider': 'varchar(24)', 'provider_call_id': 'varchar(120)', 'interaction_id': 'varchar(160)',
    'recipient_label': 'varchar(40)', 'recipient_masked': 'varchar(20)',
    'session_hash': 'varchar(64)', 'callback_hash': 'varchar(64)', 'session_expires_at': 'timestamptz',
    'presented_turns': 'integer', 'dispatched_at': 'timestamptz', 'consented_at': 'timestamptz',
    'blockers': "json NOT NULL DEFAULT '[]'", 'outcome': 'varchar(40)', 'failure': 'varchar(60)',
    'language': 'varchar(20)', 'duration_ms': 'integer', 'reserved_paise': 'integer NOT NULL DEFAULT 0',
    'settled_paise': 'integer', 'settled_at': 'timestamptz', 'reconcile_count': 'integer NOT NULL DEFAULT 0',
    'synced_at': 'timestamptz',
}


def upgrade():
    op.execute('ALTER TABLE voice_calls ' + ', '.join(
        f'ADD COLUMN {name} {kind}' for name, kind in COLUMNS.items()))
    op.execute(f"""ALTER TABLE voice_calls
        DROP CONSTRAINT voice_calls_status_check, DROP CONSTRAINT voice_calls_conversation_id_key,
        ADD CONSTRAINT voice_calls_status_check CHECK (status IN ({LIVE_STATES})),
        ADD CONSTRAINT voice_calls_mode_check CHECK (mode IN ('simulator','live')),
        ADD CONSTRAINT voice_calls_paise_check CHECK (reserved_paise >= 0 AND coalesce(settled_paise, 0) >= 0),
        ADD CONSTRAINT voice_calls_live_provider_check CHECK (
            (mode = 'live') = (provider IS NOT NULL) AND (mode = 'live' OR provider_call_id IS NULL)),
        ADD CONSTRAINT voice_calls_attempt_key UNIQUE (conversation_id, mode, attempt_number),
        ADD CONSTRAINT voice_calls_session_key UNIQUE (session_hash),
        ADD CONSTRAINT voice_calls_callback_key UNIQUE (callback_hash)""")
    op.execute('CREATE INDEX ix_voice_calls_conversation_id ON voice_calls(conversation_id)')
    op.execute("""CREATE UNIQUE INDEX uq_voice_calls_provider_call ON voice_calls(provider, provider_call_id)
        WHERE provider_call_id IS NOT NULL""")
    op.execute("""CREATE UNIQUE INDEX uq_voice_calls_open_live ON voice_calls(conversation_id)
        WHERE mode = 'live' AND status NOT IN
        ('completed','no_answer','busy','failed','cancelled','blocked')""")
    op.execute('ALTER TABLE voice_call_events ADD COLUMN response json')
    op.execute("""CREATE TABLE voice_control (
        tenant_id varchar(36) PRIMARY KEY REFERENCES tenants(id),
        paused boolean NOT NULL DEFAULT true, pause_reason varchar(60) NOT NULL DEFAULT 'not_enabled',
        balance_paise integer CHECK (balance_paise >= 0), balance_observed_at timestamptz,
        renewal_at timestamptz, updated_by varchar(36) REFERENCES users(id),
        updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
    )""")


def downgrade():
    if op.get_bind().scalar(text("SELECT count(*) FROM voice_calls WHERE mode = 'live'")):
        raise RuntimeError('Genuine call records exist. Export them before downgrading.')
    op.execute('DROP TABLE voice_control')
    op.execute('ALTER TABLE voice_call_events DROP COLUMN response')
    op.execute('DROP INDEX uq_voice_calls_open_live')
    op.execute('DROP INDEX uq_voice_calls_provider_call')
    op.execute('DROP INDEX ix_voice_calls_conversation_id')
    op.execute(f"""ALTER TABLE voice_calls DROP CONSTRAINT voice_calls_status_check,
        DROP CONSTRAINT voice_calls_live_provider_check, DROP CONSTRAINT voice_calls_paise_check,
        DROP CONSTRAINT voice_calls_mode_check, DROP CONSTRAINT voice_calls_attempt_key,
        ADD CONSTRAINT voice_calls_status_check CHECK (status IN ({STATES})),
        ADD CONSTRAINT voice_calls_conversation_id_key UNIQUE (conversation_id)""")
    op.execute('ALTER TABLE voice_calls ' + ', '.join(f'DROP COLUMN {name}' for name in COLUMNS))
