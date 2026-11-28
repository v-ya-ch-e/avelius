"""Add versioned characters, path authoring and immutable publications beside v1."""
from alembic import op

revision = "cases_0003"
down_revision = "cases_0002"


def upgrade():
    op.execute("""
        CREATE TABLE characters (
            id uuid PRIMARY KEY,
            owner_sub text,
            revision integer NOT NULL CHECK (revision > 0)
        );
        CREATE TABLE character_revisions (
            character_id uuid NOT NULL REFERENCES characters(id),
            revision integer NOT NULL CHECK (revision > 0),
            document jsonb NOT NULL,
            PRIMARY KEY (character_id, revision)
        );
        ALTER TABLE characters ADD FOREIGN KEY (id, revision)
            REFERENCES character_revisions(character_id, revision) DEFERRABLE INITIALLY DEFERRED;
        CREATE TABLE paths (
            id uuid PRIMARY KEY,
            revision integer NOT NULL CHECK (revision > 0),
            current_publication_id uuid
        );
        CREATE TABLE path_revisions (
            path_id uuid NOT NULL REFERENCES paths(id),
            revision integer NOT NULL CHECK (revision > 0),
            document jsonb NOT NULL CHECK ((document -> 'schema_version') IS NOT DISTINCT FROM '2'::jsonb),
            saved_by text NOT NULL,
            PRIMARY KEY (path_id, revision)
        );
        CREATE TABLE path_publications (
            id uuid PRIMARY KEY,
            path_id uuid NOT NULL,
            draft_revision integer NOT NULL,
            version_number integer NOT NULL CHECK (version_number > 0),
            published_by text NOT NULL,
            published_at timestamptz NOT NULL DEFAULT now(),
            snapshot jsonb NOT NULL,
            UNIQUE (path_id, version_number),
            UNIQUE (path_id, draft_revision),
            UNIQUE (path_id, id),
            FOREIGN KEY (path_id, draft_revision) REFERENCES path_revisions(path_id, revision)
        );
        ALTER TABLE paths ADD FOREIGN KEY (id, revision) REFERENCES path_revisions(path_id, revision)
            DEFERRABLE INITIALLY DEFERRED;
        ALTER TABLE paths ADD FOREIGN KEY (id, current_publication_id) REFERENCES path_publications(path_id, id)
            DEFERRABLE INITIALLY DEFERRED;
        CREATE TRIGGER immutable_path_revision BEFORE UPDATE OR DELETE ON path_revisions
            FOR EACH ROW EXECUTE FUNCTION reject_historical_change();
        CREATE TRIGGER immutable_character_revision BEFORE UPDATE OR DELETE ON character_revisions
            FOR EACH ROW EXECUTE FUNCTION reject_historical_change();
        CREATE TRIGGER immutable_path_publication BEFORE UPDATE OR DELETE ON path_publications
            FOR EACH ROW EXECUTE FUNCTION reject_historical_change();
    """)


def downgrade():
    # Binary rollback retains v2 history. Explicit downgrades must preserve it too.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM paths) OR EXISTS (SELECT FROM characters) THEN
                RAISE EXCEPTION 'Retain populated v2 history and roll back the application';
            END IF;
        END $$;
        DROP TABLE path_publications, path_revisions, paths, character_revisions, characters;
    """)
