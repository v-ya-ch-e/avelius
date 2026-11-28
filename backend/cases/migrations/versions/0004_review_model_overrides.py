"""Store review model choices beside the existing draft document."""
from alembic import op

revision = "cases_0004"
down_revision = "cases_0003"


def upgrade():
    op.execute("ALTER TABLE path_revisions ADD COLUMN review_model_overrides jsonb")


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM path_revisions WHERE review_model_overrides IS NOT NULL) THEN
                RAISE EXCEPTION 'Retain saved review models and roll back the application';
            END IF;
        END $$;
        ALTER TABLE path_revisions DROP COLUMN review_model_overrides;
    """)
