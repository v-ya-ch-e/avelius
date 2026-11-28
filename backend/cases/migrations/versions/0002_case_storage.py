"""Store case heads, append-only saved documents and numbered publications."""
from alembic import op

revision = "cases_0002"
down_revision = "cases_0001"


def upgrade():
    op.execute("""
        CREATE TABLE cases (
            id uuid PRIMARY KEY,
            draft_revision integer NOT NULL CHECK (draft_revision > 0),
            current_version_id uuid
        );
        CREATE TABLE draft_revisions (
            case_id uuid NOT NULL REFERENCES cases (id),
            revision integer NOT NULL CHECK (revision > 0),
            draft jsonb NOT NULL CHECK (jsonb_typeof(draft) = 'object'
                AND (draft -> 'schema_version') IS NOT DISTINCT FROM '1'::jsonb),
            saved_at timestamptz NOT NULL DEFAULT now(),
            saved_by text NOT NULL,
            PRIMARY KEY (case_id, revision)
        );
        CREATE TABLE publications (
            id uuid PRIMARY KEY,
            case_id uuid NOT NULL REFERENCES cases (id),
            version_number integer NOT NULL CHECK (version_number > 0),
            draft_revision integer NOT NULL,
            published_at timestamptz NOT NULL DEFAULT now(),
            published_by text NOT NULL,
            FOREIGN KEY (case_id, draft_revision) REFERENCES draft_revisions,
            UNIQUE (case_id, id),
            UNIQUE (case_id, version_number),
            UNIQUE (case_id, draft_revision)
        );
        ALTER TABLE cases
          ADD FOREIGN KEY (id, draft_revision) REFERENCES draft_revisions
            DEFERRABLE INITIALLY DEFERRED,
          ADD FOREIGN KEY (id, current_version_id) REFERENCES publications (case_id, id)
            DEFERRABLE INITIALLY DEFERRED;
        CREATE FUNCTION reject_historical_change() RETURNS trigger
          LANGUAGE plpgsql AS $$
          BEGIN
            RAISE EXCEPTION 'Case history is append-only' USING ERRCODE = '23514';
          END $$;
        CREATE TRIGGER immutable_draft BEFORE UPDATE OR DELETE ON draft_revisions
            FOR EACH ROW EXECUTE FUNCTION reject_historical_change();
        CREATE TRIGGER immutable_publication BEFORE UPDATE OR DELETE ON publications
            FOR EACH ROW EXECUTE FUNCTION reject_historical_change();
    """)


def downgrade():
    op.execute("""
        DROP TABLE cases, draft_revisions, publications;
        DROP FUNCTION reject_historical_change();
    """)
