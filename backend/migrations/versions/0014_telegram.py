"""Telegram test links, webhook deduplication and delivery status of outgoing messages. Only adds tables."""
from alembic import op

revision = '0014_telegram'
down_revision = '0013_demo_workspaces'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE telegram_links (
        id varchar(36) PRIMARY KEY,
        tenant_id varchar(36) NOT NULL REFERENCES tenants(id),
        shipment_id varchar(36) NOT NULL UNIQUE REFERENCES shipments(id),
        conversation_id varchar(36) NOT NULL UNIQUE REFERENCES conversations(id),
        created_by varchar(36) NOT NULL REFERENCES users(id),
        token_hash varchar(64) NOT NULL UNIQUE,
        recipient_label varchar(40),
        created_at timestamptz NOT NULL DEFAULT now(),
        expires_at timestamptz NOT NULL,
        used_at timestamptz,
        closed_at timestamptz,
        CHECK ((used_at IS NULL) = (recipient_label IS NULL))
    )""")
    op.execute('CREATE INDEX ix_telegram_links_tenant_id ON telegram_links(tenant_id)')
    # An account talks about one parcel at a time.
    op.execute("""CREATE UNIQUE INDEX uq_telegram_links_open ON telegram_links(recipient_label)
        WHERE used_at IS NOT NULL AND closed_at IS NULL""")
    op.execute("""CREATE TABLE telegram_updates (
        update_id bigint PRIMARY KEY,
        status varchar(12) NOT NULL CHECK (status IN ('processing', 'retry', 'done')),
        attempts integer NOT NULL DEFAULT 1,
        received_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute('CREATE INDEX ix_telegram_updates_received_at ON telegram_updates(received_at)')
    op.execute("""CREATE TABLE message_deliveries (
        message_id varchar(36) PRIMARY KEY REFERENCES messages(id),
        tenant_id varchar(36) NOT NULL REFERENCES tenants(id),
        status varchar(12) NOT NULL CHECK (status IN ('sending', 'sent', 'failed', 'uncertain')),
        provider_message_id varchar(40),
        error varchar(24),
        sent_at timestamptz
    )""")
    op.execute('CREATE INDEX ix_message_deliveries_tenant_id ON message_deliveries(tenant_id)')


def downgrade():
    op.execute('DROP TABLE message_deliveries')
    op.execute('DROP TABLE telegram_updates')
    op.execute('DROP TABLE telegram_links')
