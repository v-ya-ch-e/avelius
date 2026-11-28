"""Release helper executed inside the API container before replacement."""
import time
from pathlib import Path

from sqlalchemy import func, select

from .db import transaction
from .models_v2 import PathAttempt

DRAIN_FILE = Path("/tmp/avelius-draining")


def main():
    DRAIN_FILE.touch(mode=0o600)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        with transaction() as session:
            connected = session.scalar(select(func.count()).select_from(PathAttempt)
                                       .where(PathAttempt.phase != "ended",
                                              PathAttempt.closure.in_(("open", "closing"))))
        if not connected:
            return
        time.sleep(1)


if __name__ == "__main__":
    main()
