import logging
import sys
import time

from sqlalchemy.exc import SQLAlchemyError

from . import jobs, lifecycle, retention, review
from .db import check_database

log = logging.getLogger(__name__)


def run():
    from .events import finalize_handler

    handlers = {"close": lifecycle.close_handler, "finalize": finalize_handler,
                "review": review.review_handler}
    next_expiry = next_purge = 0.0
    while True:
        now = time.monotonic()
        try:
            if now >= next_expiry:
                lifecycle.expire_calls()
                next_expiry = now + 1
            if now >= next_purge:
                retention.maintain()
                next_purge = now + 30
            if jobs.run_once(handlers):
                continue
        except SQLAlchemyError:
            # Roll back through app.db.transaction and retry without logging query parameters.
            log.warning("Temporary database failure during worker maintenance")
        time.sleep(0.25)


def main():
    check_database()
    if "--check" not in sys.argv:
        run()


if __name__ == "__main__":
    main()
