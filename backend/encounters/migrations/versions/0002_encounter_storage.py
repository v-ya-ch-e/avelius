"""Create owned attempt, evidence and worker state with database-enforced pins."""
from alembic import op

revision = "encounters_0002"
down_revision = "encounters_0001"


def upgrade():
    op.execute("""
    CREATE TABLE attempts (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner_sub text NOT NULL, start_key uuid NOT NULL,
        case_id uuid NOT NULL, draft_revision int NOT NULL CHECK (draft_revision > 0),
        version_id uuid, is_preview bool NOT NULL, bundle jsonb NOT NULL,
        phase text NOT NULL DEFAULT 'joining' CHECK (phase IN ('joining','active','ended')),
        outcome text CHECK (outcome IN ('ended_by_student','interrupted','failed_to_start')),
        created_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz, ended_at timestamptz,
        last_activity_at timestamptz NOT NULL DEFAULT now(), provider_conversation_id text UNIQUE,
        join_intent_at timestamptz, join_client text CHECK (join_client IN ('web','ios')),
        reconnect_attempted bool NOT NULL DEFAULT false,
        join_secret_enc bytea, join_expires_at timestamptz,
        closure text NOT NULL DEFAULT 'not_opened' CHECK (closure IN
          ('not_opened','open','closing','confirmed','unconfirmed')),
        transcript_status text NOT NULL DEFAULT 'pending' CHECK (transcript_status IN
          ('pending','complete','partial','unavailable')),
        transcript_revision int NOT NULL DEFAULT 0 CHECK (transcript_revision >= 0),
        review_status text NOT NULL DEFAULT 'not_started' CHECK (review_status IN
          ('not_started','preparing','available','failed','unavailable')), review_reason text,
        final_source_revision int CHECK (final_source_revision >= 0), final_digest text,
        transcript_has_gaps bool NOT NULL DEFAULT false, pending_playback jsonb NOT NULL DEFAULT '{}',
        UNIQUE(owner_sub,start_key),
        CHECK (is_preview = (version_id IS NULL)),
        CHECK (bundle ?& ARRAY['case_id','draft_revision','version_id','version_number','selected_preset','facts']
           AND (bundle->>'case_id')::uuid IS NOT DISTINCT FROM case_id
           AND (bundle->>'draft_revision')::int IS NOT DISTINCT FROM draft_revision
           AND (bundle->>'version_id')::uuid IS NOT DISTINCT FROM version_id
           AND (bundle->>'version_number' IS NULL) = is_preview),
        CHECK ((phase = 'ended') = (ended_at IS NOT NULL) AND (phase = 'ended') = (outcome IS NOT NULL)),
        CHECK ((phase = 'joining' OR outcome IS NOT DISTINCT FROM 'failed_to_start') = (started_at IS NULL)),
        CHECK (started_at >= created_at AND ended_at >= created_at AND ended_at >= started_at)
    );
    CREATE INDEX attempts_learner_recency ON attempts(owner_sub, ended_at DESC);
    CREATE INDEX attempts_studio ON attempts(case_id,version_id,created_at DESC,id DESC) WHERE NOT is_preview;
    CREATE INDEX attempts_join_rate ON attempts(owner_sub,join_intent_at) WHERE join_intent_at IS NOT NULL;

    CREATE FUNCTION protect_attempt_pin() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF (OLD.id, OLD.case_id, OLD.bundle, OLD.draft_revision, OLD.version_id, OLD.is_preview,
          OLD.owner_sub, OLD.start_key, OLD.created_at) IS DISTINCT FROM
         (NEW.id, NEW.case_id, NEW.bundle, NEW.draft_revision, NEW.version_id, NEW.is_preview,
          NEW.owner_sub, NEW.start_key, NEW.created_at) THEN
        RAISE EXCEPTION 'Immutable attempt pin' USING ERRCODE='23514';
      END IF;
      IF OLD.provider_conversation_id IS NOT NULL AND
         OLD.provider_conversation_id IS DISTINCT FROM NEW.provider_conversation_id THEN
        RAISE EXCEPTION 'Immutable conversation binding' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER immutable_attempt BEFORE UPDATE ON attempts FOR EACH ROW EXECUTE FUNCTION protect_attempt_pin();

    CREATE TABLE turns (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), attempt_id uuid NOT NULL REFERENCES attempts ON DELETE CASCADE,
      speaker text NOT NULL CHECK (speaker IN ('student','patient')), start_ms int NOT NULL CHECK (start_ms >= 0),
      end_ms int CHECK (end_ms >= start_ms), text text NOT NULL,
      finality text NOT NULL CHECK (finality IN ('provisional','final')),
      delivery text NOT NULL CHECK (delivery IN ('captured','played','partial','unverified')),
      interrupted bool NOT NULL DEFAULT false, played_through_ms int CHECK (played_through_ms >= 0),
      verified_prefix_chars int NOT NULL DEFAULT 0 CHECK (verified_prefix_chars BETWEEN 0 AND char_length(text)),
      source_keys jsonb NOT NULL DEFAULT '{}', source_revision int NOT NULL DEFAULT 0 CHECK (source_revision >= 0),
      source_state jsonb NOT NULL DEFAULT '{}', UNIQUE(attempt_id,id)
    );
    CREATE INDEX turns_order ON turns(attempt_id,start_ms,id);
    CREATE TABLE disclosure_events (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), attempt_id uuid NOT NULL REFERENCES attempts ON DELETE CASCADE,
      fact_id uuid NOT NULL, state text NOT NULL CHECK (state IN ('permitted','revealed')),
      trigger_turn_id uuid, patient_turn_id uuid, at_ms int NOT NULL CHECK (at_ms >= 0),
      FOREIGN KEY (attempt_id,trigger_turn_id) REFERENCES turns(attempt_id,id),
      FOREIGN KEY (attempt_id,patient_turn_id) REFERENCES turns(attempt_id,id),
      CHECK (state <> 'revealed' OR patient_turn_id IS NOT NULL),
      UNIQUE NULLS NOT DISTINCT (attempt_id,fact_id,state,trigger_turn_id,patient_turn_id)
    );
    CREATE FUNCTION validate_disclosure() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM attempts a CROSS JOIN LATERAL jsonb_array_elements(a.bundle->'facts') f
         WHERE a.id = NEW.attempt_id AND f->>'id' = NEW.fact_id::text) THEN
        RAISE EXCEPTION 'Fact is outside pin' USING ERRCODE='23514';
      END IF;
      IF NEW.patient_turn_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM turns WHERE id = NEW.patient_turn_id
          AND attempt_id = NEW.attempt_id AND speaker='patient') THEN
        RAISE EXCEPTION 'Invalid patient evidence' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER check_disclosure BEFORE INSERT OR UPDATE ON disclosure_events
      FOR EACH ROW EXECUTE FUNCTION validate_disclosure();

    CREATE TABLE event_receipts (
      attempt_id uuid NOT NULL REFERENCES attempts ON DELETE CASCADE, source text NOT NULL, event_key text NOT NULL,
      received_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(attempt_id,source,event_key)
    );
    CREATE TABLE reviews (
      attempt_id uuid NOT NULL REFERENCES attempts ON DELETE CASCADE,
      transcript_revision int NOT NULL CHECK (transcript_revision >= 0), content jsonb NOT NULL,
      generated_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(attempt_id,transcript_revision),
      CHECK ((content->>'transcript_revision')::int IS NOT DISTINCT FROM transcript_revision)
    );
    CREATE FUNCTION validate_review_links() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF EXISTS (
        SELECT 1 FROM (
          SELECT jsonb_path_query(NEW.content, '$.**.turn_id') AS ref
          UNION ALL SELECT jsonb_path_query(NEW.content, '$.moments[*].turn_ids[*]')
        ) refs WHERE NOT EXISTS (
          SELECT 1 FROM turns t WHERE t.attempt_id = NEW.attempt_id AND t.id::text = refs.ref #>> '{}'
        )
      ) THEN RAISE EXCEPTION 'Evidence outside attempt' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER check_review_links BEFORE INSERT OR UPDATE ON reviews
      FOR EACH ROW EXECUTE FUNCTION validate_review_links();
    CREATE TABLE jobs (
      attempt_id uuid NOT NULL REFERENCES attempts ON DELETE CASCADE,
      kind text NOT NULL CHECK (kind IN ('finalize','close','review')),
      revision int NOT NULL CHECK (revision >= 0 AND (kind = 'review' OR revision = 0)),
      run_after timestamptz NOT NULL, tries int NOT NULL DEFAULT 0 CHECK (tries >= 0),
      lease_id uuid, lease_until timestamptz, CHECK ((lease_id IS NULL) = (lease_until IS NULL)),
      PRIMARY KEY(attempt_id,kind,revision)
    );
    CREATE INDEX jobs_due ON jobs(run_after)
    """)


def downgrade():
    op.execute("DROP TABLE jobs,reviews,event_receipts,disclosure_events,turns,attempts")
    op.execute("DROP FUNCTION IF EXISTS protect_attempt_pin(), validate_disclosure(), validate_review_links()")
