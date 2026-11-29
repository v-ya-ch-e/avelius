"""Wait for a verified farewell and a quiet reply window before ending practice."""
import re
from dataclasses import dataclass
from uuid import UUID

from .media_stream import spoken_text

END_OF_FAREWELL = re.compile(
    r"(?:^|[,.;:!…–—]\s*)(?:good[ -]?bye|bye(?:[ -]bye| for now)?|take care)[.!…]*\Z", re.IGNORECASE,
)
REPLY_TO_FAREWELL = re.compile(r"(?:(?:thank you|thanks)[.! ,]*)(?:(?:good[ -]?bye|bye)[.! ]*)?"
                              r"|(?:good[ -]?bye|bye)[.! ]*", re.IGNORECASE)
REPLY_SECONDS = 2.0
QUIET_SECONDS = 0.6
FAREWELL_SECONDS = 20.0


def is_clear_farewell(text):
    return "?" not in text and END_OF_FAREWELL.search(text.strip()) is not None


@dataclass
class PracticeWrapUp:
    offered_at: float
    output_boundary: int
    candidate: tuple[UUID, str] | None = None
    candidate_at: float = 0.0

    def confirmed(self, stream, now):
        applied_at = stream.peer.farewell_applied_at
        item = stream.output
        farewell = spoken_text(item.text) if item else ""
        if (applied_at is None or not item or now - self.offered_at > FAREWELL_SECONDS
                or item.start_ms < max(applied_at, self.output_boundary) or not item.played
                or item.stopped or not is_clear_farewell(farewell)):
            self.candidate = None
            return None
        candidate = (item.turn_id, farewell)
        if candidate != self.candidate:
            self.candidate = candidate
            self.candidate_at = now
        if now - self.candidate_at < REPLY_SECONDS:
            return None
        if stream.last_learner_speech < self.candidate_at - QUIET_SECONDS:
            return candidate
        reply = stream.student
        if (now - stream.last_learner_speech >= QUIET_SECONDS and reply and reply.start_ms >= item.start_ms
                and REPLY_TO_FAREWELL.fullmatch(spoken_text(reply.text).strip())):
            return candidate
        return None
