"""Keep the language the courier lists for the customer. No name or phone number is stored."""
from alembic import op

revision = '0012_preferred_language'
down_revision = '0011_voice_live'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('ALTER TABLE shipments ADD COLUMN IF NOT EXISTS preferred_language varchar(20)')


def downgrade():
    op.execute('ALTER TABLE shipments DROP COLUMN preferred_language')
