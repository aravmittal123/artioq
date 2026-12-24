"""Initial domain schema."""
from alembic import op
from app.db import Base
from app import models  # noqa

revision = '0001_initial'
down_revision = None
branch_labels = None
depends_on = None


# New tables belong to their own migration, including on empty databases.
INITIAL_TABLES = (
    'tenants', 'users', 'tenant_memberships', 'brands', 'shipments',
    'ndr_events', 'conversations', 'messages', 'proposals', 'outcomes',
    'tms_operations', 'timeline_events', 'jobs', 'opt_outs', 'provider_usage',
)


def upgrade():
    Base.metadata.create_all(op.get_bind(), tables=[Base.metadata.tables[name] for name in INITIAL_TABLES])


def downgrade():
    Base.metadata.drop_all(op.get_bind(), tables=[Base.metadata.tables[name] for name in INITIAL_TABLES])
