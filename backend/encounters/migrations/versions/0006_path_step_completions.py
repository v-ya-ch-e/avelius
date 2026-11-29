"""Keep successful course progress after supporting attempts expire."""
from alembic import op

revision = "encounters_0006"
down_revision = "encounters_0005"


def upgrade():
    op.execute("""
        CREATE TABLE path_step_completions (
            owner_sub text NOT NULL,
            path_id uuid NOT NULL,
            publication_id uuid NOT NULL,
            step_id uuid NOT NULL,
            PRIMARY KEY (owner_sub, path_id, publication_id, step_id)
        )
    """)


def downgrade():
    raise RuntimeError("Retain course completion data when rolling back the application.")
