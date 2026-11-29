"""Store course lessons alongside the compatible path revision document."""
from alembic import op

revision = "cases_0005"
down_revision = "cases_0004"


def upgrade():
    op.execute("ALTER TABLE path_revisions ADD COLUMN lesson_layout jsonb")


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM path_revisions WHERE lesson_layout IS NOT NULL) THEN
                RAISE EXCEPTION 'Retain saved lessons and roll back the application';
            END IF;
        END $$;
        ALTER TABLE path_revisions DROP COLUMN lesson_layout;
    """)
