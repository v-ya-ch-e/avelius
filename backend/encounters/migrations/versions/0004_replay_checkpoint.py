"""Bind each new practice replay to the original learner turn."""
from alembic import op

revision = "encounters_0004"
down_revision = "encounters_0003"


def upgrade():
    op.execute("""
    ALTER TABLE path_attempts ADD COLUMN checkpoint_turn_id uuid;
    CREATE FUNCTION protect_replay_boundary() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF (TG_OP = 'INSERT' AND (NEW.mode = 'replay') <> (NEW.checkpoint_turn_id IS NOT NULL)) OR
         (TG_OP = 'UPDATE' AND OLD.checkpoint_turn_id IS DISTINCT FROM NEW.checkpoint_turn_id) THEN
        RAISE EXCEPTION 'Immutable replay checkpoint' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER immutable_replay_boundary BEFORE INSERT OR UPDATE ON path_attempts
      FOR EACH ROW EXECUTE FUNCTION protect_replay_boundary();
    """)


def downgrade():
    raise RuntimeError("Use application rollback to preserve replay checkpoints.")
