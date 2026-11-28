"""Add path call pins, relay bindings and revision-specific evidence beside v1."""
from alembic import op

revision = "encounters_0003"
down_revision = "encounters_0002"


def upgrade():
    op.execute("""
    CREATE TABLE path_attempts (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner_sub text NOT NULL, start_key uuid NOT NULL,
      path_id uuid NOT NULL, step_id uuid NOT NULL, publication_id uuid,
      draft_revision int NOT NULL CHECK (draft_revision > 0),
      mode text NOT NULL CHECK (mode IN ('practice','exam','preview','replay')), pin jsonb NOT NULL,
      parent_attempt_id uuid REFERENCES path_attempts ON DELETE CASCADE, parent_revision int, moment_id uuid,
      replay_history jsonb NOT NULL DEFAULT '[]',
      phase text NOT NULL DEFAULT 'joining' CHECK (phase IN ('joining','active','ended')),
      outcome text CHECK (outcome IN ('ended_by_student','interrupted','failed_to_start')),
      closure text NOT NULL DEFAULT 'not_opened' CHECK (closure IN ('not_opened','open','closing','confirmed','unconfirmed')),
      created_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz, ended_at timestamptz,
      last_activity_at timestamptz NOT NULL DEFAULT now(),
      ticket_nonce uuid, ticket_expires_at timestamptz, binding_intent_at timestamptz, provider_id text UNIQUE,
      detached bool NOT NULL DEFAULT false, media_epoch int NOT NULL DEFAULT 0 CHECK (media_epoch >= 0),
      transcript_status text NOT NULL DEFAULT 'pending' CHECK (transcript_status IN ('pending','complete','partial','unavailable')),
      transcript_revision int NOT NULL DEFAULT 0 CHECK (transcript_revision >= 0),
      review_status text NOT NULL DEFAULT 'not_started' CHECK (review_status IN ('not_started','preparing','available','failed','unavailable')),
      review_reason text, observation_calls int NOT NULL DEFAULT 0 CHECK (observation_calls >= 0),
      UNIQUE(owner_sub,start_key),
      CHECK ((ticket_nonce IS NULL) = (ticket_expires_at IS NULL)),
      CHECK ((mode = 'preview') = (publication_id IS NULL)),
      CHECK ((mode = 'replay') = (parent_attempt_id IS NOT NULL)
         AND (mode = 'replay') = (parent_revision IS NOT NULL)
         AND (mode = 'replay') = (moment_id IS NOT NULL) AND id <> parent_attempt_id),
      CHECK (pin ?& ARRAY['schema_version','path_id','step_id','publication_id','draft_revision','actor','assessment','brief']
          AND pin->>'schema_version' IS NOT DISTINCT FROM '2'
          AND (pin->>'path_id')::uuid IS NOT DISTINCT FROM path_id
          AND (pin->>'step_id')::uuid IS NOT DISTINCT FROM step_id
          AND (pin->>'publication_id')::uuid IS NOT DISTINCT FROM publication_id
          AND (pin->>'draft_revision')::int IS NOT DISTINCT FROM draft_revision
          AND (mode = 'preview' OR pin->'brief'->>'mode' IS NOT DISTINCT FROM
               CASE WHEN mode = 'replay' THEN 'practice' ELSE mode END)),
      CHECK ((phase = 'ended') = (ended_at IS NOT NULL) AND (phase = 'ended') = (outcome IS NOT NULL)),
      CHECK ((phase = 'joining' OR outcome IS NOT DISTINCT FROM 'failed_to_start') = (started_at IS NULL)),
      CHECK (started_at >= created_at AND ended_at >= created_at AND ended_at >= started_at)
    );
    CREATE INDEX path_studio_attempts ON path_attempts(path_id,publication_id,step_id,created_at DESC,id DESC)
        WHERE mode IN ('practice','exam');
    CREATE INDEX path_progress ON path_attempts(owner_sub,path_id,publication_id) WHERE mode IN ('practice','exam');
    CREATE INDEX path_bindings ON path_attempts(owner_sub,binding_intent_at) WHERE binding_intent_at IS NOT NULL;
    CREATE FUNCTION protect_path_pin() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF (OLD.id,OLD.owner_sub,OLD.start_key,OLD.path_id,OLD.step_id,OLD.publication_id,OLD.draft_revision,
          OLD.pin,OLD.mode,OLD.parent_attempt_id,OLD.parent_revision,OLD.moment_id,OLD.replay_history,OLD.created_at)
          IS DISTINCT FROM
         (NEW.id,NEW.owner_sub,NEW.start_key,NEW.path_id,NEW.step_id,NEW.publication_id,NEW.draft_revision,
          NEW.pin,NEW.mode,NEW.parent_attempt_id,NEW.parent_revision,NEW.moment_id,NEW.replay_history,NEW.created_at)
         OR (OLD.provider_id IS NOT NULL AND OLD.provider_id IS DISTINCT FROM NEW.provider_id) THEN
          RAISE EXCEPTION 'Immutable path assignment' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER immutable_path_pin BEFORE UPDATE ON path_attempts FOR EACH ROW EXECUTE FUNCTION protect_path_pin();
    CREATE TABLE stream_items (
      attempt_id uuid NOT NULL REFERENCES path_attempts ON DELETE CASCADE, item_key text NOT NULL, state jsonb NOT NULL,
      PRIMARY KEY(attempt_id,item_key)
    );
    CREATE TABLE stream_receipts (
      attempt_id uuid NOT NULL REFERENCES path_attempts ON DELETE CASCADE, event_key text NOT NULL,
      PRIMARY KEY(attempt_id,event_key)
    );
    CREATE TABLE path_transcripts (
      attempt_id uuid NOT NULL REFERENCES path_attempts ON DELETE CASCADE, revision int NOT NULL CHECK (revision >= 0),
      turns jsonb NOT NULL CHECK (jsonb_typeof(turns) = 'array'), PRIMARY KEY(attempt_id,revision)
    );
    CREATE TABLE path_observations (
      attempt_id uuid NOT NULL REFERENCES path_attempts ON DELETE CASCADE, revision int NOT NULL CHECK (revision >= 0),
      content jsonb NOT NULL, PRIMARY KEY(attempt_id,revision)
    );
    CREATE TABLE path_reviews (
      attempt_id uuid NOT NULL REFERENCES path_attempts ON DELETE CASCADE, revision int NOT NULL CHECK (revision >= 0),
      content jsonb NOT NULL CHECK ((content->>'transcript_revision')::int IS NOT DISTINCT FROM revision),
      PRIMARY KEY(attempt_id,revision)
    );
    CREATE TABLE path_jobs (
      attempt_id uuid NOT NULL REFERENCES path_attempts ON DELETE CASCADE,
      kind text NOT NULL CHECK (kind IN ('observe','review')), revision int NOT NULL CHECK (revision >= 0),
      run_after timestamptz NOT NULL, tries int NOT NULL DEFAULT 0 CHECK (tries >= 0),
      lease_id uuid, lease_until timestamptz, CHECK ((lease_id IS NULL) = (lease_until IS NULL)),
      PRIMARY KEY(attempt_id,kind,revision)
    );
    CREATE INDEX path_jobs_due ON path_jobs(kind,run_after);
    CREATE TABLE path_worker_state (key text PRIMARY KEY, updated_at timestamptz NOT NULL, count int NOT NULL DEFAULT 0)
    """)


def downgrade():
    # Application rollback uses the v1 reader or disables v2 admissions. Preserve durable v2 data.
    raise RuntimeError("Use application rollback. Downgrading this revision would discard path attempts.")
