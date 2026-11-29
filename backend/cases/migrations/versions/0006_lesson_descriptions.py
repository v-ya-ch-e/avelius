"""Keep public lesson descriptions with the immutable draft revision."""
from alembic import op

revision = "cases_0006"
down_revision = "cases_0005"


def upgrade():
    op.execute("ALTER TABLE path_revisions ADD COLUMN lesson_descriptions jsonb")


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM path_revisions WHERE lesson_descriptions IS NOT NULL) THEN
                RAISE EXCEPTION 'Retain saved lesson descriptions and roll back the application';
            END IF;
        END $$;
        ALTER TABLE path_revisions DROP COLUMN lesson_descriptions;
    """)
