"""Keep incomplete reschedule details between customer turns."""
from alembic import op

revision = '0006_recovery_slots'
down_revision = '0005_eval_sessions'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE recovery_slots (
        conversation_id varchar(36) PRIMARY KEY REFERENCES conversations(id),
        delivery_date date,
        slot varchar(16) CHECK (slot IN ('morning','afternoon','evening'))
    )""")


def downgrade():
    op.drop_table('recovery_slots')
