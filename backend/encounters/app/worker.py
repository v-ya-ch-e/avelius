import logging
import sys
import time
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from .db import check_database

log = logging.getLogger(__name__)
HEARTBEAT = Path("/tmp/avelius-worker-heartbeat")


def run():
    from . import assessment_jobs, attempts_v2, jobs, lifecycle, retention, review
    from .events import finalize_handler

    handlers = {"close": lifecycle.close_handler, "finalize": finalize_handler,
                "review": review.review_handler}
    next_expiry = next_purge = 0.0
    while True:
        now = time.monotonic()
        try:
            if now >= next_expiry:
                lifecycle.expire_calls()
                attempts_v2.expire_calls()
                next_expiry = now + 1
            if now >= next_purge:
                retention.maintain()
                next_purge = now + 30
            HEARTBEAT.touch(mode=0o600)
            legacy_work = jobs.run_once(handlers)
            path_work = assessment_jobs.run_once()
            if legacy_work or path_work:
                continue
        except SQLAlchemyError:
            # Roll back through app.db.transaction and retry without logging query parameters.
            log.warning("Temporary database failure during worker maintenance")
        time.sleep(0.25)


def main():
    check_database()
    if "--check" not in sys.argv:
        run()
    elif not HEARTBEAT.exists() or time.time() - HEARTBEAT.stat().st_mtime > 90:
        raise SystemExit("Worker heartbeat is stale")


if __name__ == "__main__":
    main()
