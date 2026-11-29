"""Keep ownership, invitations and memberships beside immutable course history."""
from alembic import op

revision = "cases_0008"
down_revision = "cases_0007"


def upgrade():
    op.execute("""
        CREATE TABLE course_owners (
            path_id uuid PRIMARY KEY REFERENCES paths(id),
            account_id uuid NOT NULL REFERENCES accounts(id),
            create_key uuid,
            request_fingerprint bytea,
            UNIQUE (account_id, create_key),
            CHECK ((create_key IS NULL) = (request_fingerprint IS NULL))
        );
        CREATE INDEX course_owners_account ON course_owners (account_id);
        CREATE TABLE course_invites (
            path_id uuid PRIMARY KEY REFERENCES course_owners(path_id),
            digest bytea NOT NULL UNIQUE,
            encrypted_code bytea NOT NULL,
            generation uuid NOT NULL
        );
        CREATE TABLE course_invite_operations (
            path_id uuid NOT NULL REFERENCES course_invites(path_id),
            operation_id uuid NOT NULL,
            action text NOT NULL CHECK (action IN ('create', 'replace')),
            generation uuid NOT NULL,
            PRIMARY KEY (path_id, operation_id)
        );
        CREATE TABLE course_enrollments (
            path_id uuid NOT NULL REFERENCES course_owners(path_id),
            account_id uuid NOT NULL REFERENCES accounts(id),
            active boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (path_id, account_id)
        );
        CREATE INDEX course_enrollments_account ON course_enrollments (account_id, path_id) WHERE active;
        CREATE TABLE account_character_grants (
            account_id uuid NOT NULL REFERENCES accounts(id),
            character_id uuid NOT NULL REFERENCES characters(id),
            PRIMARY KEY (account_id, character_id)
        );
        CREATE TABLE account_archive_grants (
            account_id uuid NOT NULL REFERENCES accounts(id),
            case_id uuid NOT NULL,
            PRIMARY KEY (account_id, case_id)
        );
        CREATE TABLE legacy_account_mappings (
            legacy_subject text NOT NULL,
            role text NOT NULL CHECK (role IN ('educator', 'learner')),
            account_id uuid NOT NULL UNIQUE REFERENCES accounts(id),
            manifest_digest bytea NOT NULL,
            cutover_at timestamptz,
            PRIMARY KEY (legacy_subject, role)
        );
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM course_owners) OR EXISTS (SELECT FROM legacy_account_mappings)
                OR EXISTS (SELECT FROM account_character_grants) OR EXISTS (SELECT FROM account_archive_grants) THEN
                RAISE EXCEPTION 'Retain course access data and roll back the application';
            END IF;
        END $$;
        DROP TABLE legacy_account_mappings, account_archive_grants, account_character_grants, course_enrollments,
            course_invite_operations, course_invites, course_owners;
    """)
