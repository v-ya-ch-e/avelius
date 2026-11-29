"""Add role-bound accounts, device sessions and shared rate counters."""
from alembic import op

revision = "cases_0007"
down_revision = "cases_0006"


def upgrade():
    op.execute("""
        CREATE TABLE accounts (
            id uuid PRIMARY KEY,
            subject text NOT NULL UNIQUE,
            role text NOT NULL CHECK (role IN ('educator', 'learner')),
            display_name text NOT NULL,
            email text NOT NULL,
            normalized_email text NOT NULL UNIQUE,
            password_hash text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE account_sessions (
            id uuid PRIMARY KEY,
            account_id uuid NOT NULL REFERENCES accounts (id) ON DELETE CASCADE,
            kind text NOT NULL CHECK (kind IN ('studio', 'learner')),
            current_digest bytea NOT NULL UNIQUE,
            idle_expires_at timestamptz NOT NULL,
            absolute_expires_at timestamptz NOT NULL,
            last_seen_at timestamptz NOT NULL,
            revoked_at timestamptz,
            CHECK (idle_expires_at <= absolute_expires_at)
        );
        CREATE INDEX account_sessions_account_idx ON account_sessions (account_id);
        CREATE INDEX account_sessions_idle_idx ON account_sessions (idle_expires_at);
        CREATE TABLE account_refresh_credentials (
            digest bytea PRIMARY KEY,
            session_id uuid NOT NULL REFERENCES account_sessions (id) ON DELETE CASCADE,
            operation_id uuid,
            replay_expires_at timestamptz,
            successor_digest bytea,
            successor_ciphertext bytea,
            UNIQUE (session_id, operation_id)
        );
        CREATE INDEX account_refresh_replay_expiry_idx ON account_refresh_credentials (replay_expires_at)
            WHERE successor_ciphertext IS NOT NULL;
        CREATE TABLE account_rate_counters (
            operation text NOT NULL,
            bucket bytea NOT NULL,
            expires_at timestamptz NOT NULL,
            requests integer NOT NULL,
            PRIMARY KEY (operation, bucket, expires_at)
        );
        CREATE INDEX account_rate_counters_expiry_idx ON account_rate_counters (expires_at);
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM accounts) THEN
                RAISE EXCEPTION 'Retain accounts and roll back to a compatible application';
            END IF;
        END $$;
        DROP TABLE account_rate_counters, account_refresh_credentials, account_sessions, accounts;
    """)
