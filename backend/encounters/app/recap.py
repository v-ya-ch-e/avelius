"""Build learner-facing recaps and practice guidance from verified evidence."""
import re


PARTIAL_COVERAGE = "This recap covers the saved part of the call."
INSUFFICIENT_DETAIL = "There isn’t enough detail in the saved dialogue to summarize the conversation."
SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")
LEADING_FILLER = re.compile(r"^(?:(?:sure|okay|well|yeah|um|uh|I mean(?: like)?)[,.]?\s+)+", re.I)
FIRST_PERSON = re.compile(r"\b(?:I'm|I've|I'll|I'd|I am|I wasn't|I was|I|my|me|myself)\b", re.I)
REPORTED_VOICE = {
    "i'm": "they’re", "i've": "they’ve", "i'll": "they’ll", "i'd": "they’d",
    "i am": "they are", "i wasn't": "they weren’t", "i was": "they were", "i": "they", "my": "their",
    "me": "them", "myself": "themselves",
}
REPORT_START = re.compile(
    r"^(?:(?P<duration>(?:for )?(?:\d+|two|three|four|five|six|seven|eight|nine|ten|several|a few)"
    r" (?:days|weeks|months|years)),? )?"
    r"(?P<clause>(?:I\b|my\b).*)$", re.I
)
BARE_ACKNOWLEDGMENT = re.compile(r"(?:I (?:guess|think|see|know)|I (?:don't|do not) know|I'm (?:fine|good))", re.I)


def with_coverage(summary, *, complete):
    return summary if complete else f"{PARTIAL_COVERAGE} {summary}"


def _patient_report(sentence):
    # Use only standalone first-person statements. Preserve tense, qualifiers and negation.
    line = LEADING_FILLER.sub("", sentence.replace("’", "'")).rstrip(". ")
    match = REPORT_START.fullmatch(line)
    if (not match or len(line.split()) < 4 or len(line) > 245 or sentence.endswith(("…", "..."))
            or re.search(r'[?!"“”]|\b(?:you|your|yours)\b', line, re.I)
            or BARE_ACKNOWLEDGMENT.fullmatch(line)):
        return None
    clause = FIRST_PERSON.sub(lambda word: REPORTED_VOICE[word[0].lower()], match["clause"])
    if not clause.startswith(("they", "their")):
        return None
    duration = match["duration"]
    if duration:
        duration = duration.lower()
        if not duration.startswith("for "):
            duration = f"for {duration}"
        clause = f"{duration}, {clause}"
    return clause


def conversation_recap(turns, *, complete):
    """Immediate extractive fallback for pending, unavailable and older reviews."""
    if not turns:
        return "No complete spoken turns were available to review.", []
    speakers = {turn["speaker"] for turn in turns.values()}
    if len(speakers) == 1:
        who = "your side" if "student" in speakers else "the patient’s side"
        return f"Only {who} of the conversation was available to review.", []

    reports = []
    for turn in turns.values():
        if turn["speaker"] != "patient":
            continue
        lines = []
        for sentence in SENTENCE_BOUNDARY.split(turn["text"].strip()):
            if report := _patient_report(sentence):
                lines.append((report, {"turn_id": turn["id"], "quote": sentence}))
        if lines:
            reports.append(lines[:2])
    if not reports:
        return with_coverage(INSUFFICIENT_DETAIL, complete=complete), []

    # Prefer a coherent account from a single patient turn, favoring recent details.
    selected = max(reversed(reports), key=lambda lines: sum(min(len(line.split()), 16) for line, _ in lines))
    sentences = [f"The patient said that {selected[0][0]}."]
    if len(selected) == 2:
        sentences.append(f"They also mentioned that {selected[1][0]}.")
    return with_coverage(" ".join(sentences), complete=complete), [source for _, source in selected]


def practice_focus(turns, objectives, results, mode):
    if mode == "exam" or {turn["speaker"] for turn in turns.values()} != {"student", "patient"}:
        return None
    statuses = {str(result["objective_id"]): result["status"] for result in results}
    if {"partly_demonstrated", "not_observed"}.intersection(statuses.values()):
        return None
    focus = next((obj["public_focus"] for obj in objectives
                  if statuses.get(str(obj["id"])) == "cannot_assess"), None)
    return f"For your next practice, focus on this goal. {focus}" if focus else None
