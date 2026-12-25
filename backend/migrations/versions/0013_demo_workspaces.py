"""Isolated guest workspaces with a simulated courier, proposal times, and one-trip courier budgeting."""
from alembic import op

revision = '0013_demo_workspaces'
down_revision = '0012_preferred_language'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE demo_workspaces (
        tenant_id varchar(36) PRIMARY KEY REFERENCES tenants(id),
        user_id varchar(36) NOT NULL UNIQUE REFERENCES users(id),
        display_name varchar(60) NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        expires_at timestamptz NOT NULL,
        last_used_at timestamptz
    )""")
    op.execute('CREATE INDEX ix_demo_workspaces_expires_at ON demo_workspaces(expires_at)')
    op.execute("""CREATE TABLE demo_courier (
        tenant_id varchar(36) NOT NULL REFERENCES demo_workspaces(tenant_id),
        awb varchar(100) NOT NULL,
        state json NOT NULL,
        fault varchar(24) CHECK (fault IN ('lost_response', 'reads_down')),
        writes integer NOT NULL DEFAULT 0,
        operation_keys json NOT NULL DEFAULT '[]',
        PRIMARY KEY (tenant_id, awb)
    )""")
    # Older proposals keep an unknown time instead of a made-up one.
    op.execute('ALTER TABLE proposals ADD COLUMN IF NOT EXISTS created_at timestamptz')
    op.execute('ALTER TABLE proposals ALTER COLUMN created_at SET DEFAULT now()')
    op.execute('CREATE INDEX ix_proposals_conversation_id ON proposals(conversation_id)')
    op.execute('CREATE INDEX ix_ndr_events_tenant_occurred ON ndr_events(tenant_id, occurred_at)')
    op.execute('CREATE INDEX ix_timeline_events_tenant_created ON timeline_events(tenant_id, created_at)')
    # Same rules as before in one round trip. Each statement in a volatile function sees the latest rows after the lock.
    op.execute("""CREATE FUNCTION tms_reserve(p_scope varchar, p_limit integer, p_cooldown double precision)
        RETURNS double precision LANGUAGE plpgsql AS $$
        DECLARE ts timestamptz; until_at timestamptz; used integer; oldest timestamptz;
        BEGIN
            INSERT INTO tms_quota(scope) VALUES (p_scope) ON CONFLICT DO NOTHING;
            SELECT cooldown INTO until_at FROM tms_quota WHERE scope = p_scope FOR UPDATE;
            ts := clock_timestamp();
            IF p_cooldown IS NOT NULL THEN
                UPDATE tms_quota SET cooldown = greatest(cooldown, ts + make_interval(secs => p_cooldown))
                WHERE scope = p_scope;
                RETURN 0;
            END IF;
            IF until_at > ts THEN RETURN extract(epoch FROM until_at - ts); END IF;
            DELETE FROM tms_reservations WHERE scope = p_scope AND reserved_at <= ts - interval '60 seconds';
            SELECT count(*) INTO used FROM tms_reservations WHERE scope = p_scope;
            IF used >= p_limit THEN
                SELECT reserved_at INTO oldest FROM tms_reservations WHERE scope = p_scope
                ORDER BY reserved_at OFFSET used - p_limit LIMIT 1;
                RETURN extract(epoch FROM oldest - (ts - interval '60 seconds'));
            END IF;
            INSERT INTO tms_reservations VALUES (p_scope, ts);
            RETURN 0;
        END $$""")


def downgrade():
    op.execute('DROP FUNCTION tms_reserve(varchar, integer, double precision)')
    op.execute('DROP INDEX ix_timeline_events_tenant_created')
    op.execute('DROP INDEX ix_ndr_events_tenant_occurred')
    op.execute('DROP INDEX ix_proposals_conversation_id')
    op.execute('ALTER TABLE proposals DROP COLUMN created_at')
    op.execute('DROP TABLE demo_courier')
    op.execute('DROP TABLE demo_workspaces')
