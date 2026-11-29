"""Negotiate live feedback and record automatic practice endings."""
from alembic import op

revision = "encounters_0005"
down_revision = "encounters_0004"


def upgrade():
    op.execute("""
    ALTER TABLE path_attempts
        ADD COLUMN live_progress bool NOT NULL DEFAULT false CHECK (NOT live_progress OR mode = 'practice'),
        ADD COLUMN auto_completed bool NOT NULL DEFAULT false CHECK (
            NOT auto_completed OR (mode = 'practice' AND live_progress
                AND outcome IS NOT DISTINCT FROM 'ended_by_student'));
    """)


def downgrade():
    raise RuntimeError("Retain automatic practice outcomes when rolling back the application.")
