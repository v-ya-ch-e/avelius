"""Record which recaps passed transcript-only generation and verification."""
from alembic import op
import sqlalchemy as sa

revision = "encounters_0007"
down_revision = "encounters_0006"


def upgrade():
    op.add_column("path_reviews", sa.Column("recap_verified", sa.Boolean(),
                                           nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("path_reviews", "recap_verified")
