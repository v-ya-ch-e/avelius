"""Build learner-facing recaps and practice guidance from verified evidence."""
import re


SOCIAL = re.compile(
    r"(?:hi|hello|hey|good (?:morning|afternoon|evening)|goodbye|bye|"
    r"(?:hey |hi |hello )?(?:how are you(?: doing)?|how is it going|how's it going)(?: today)?|"
    r"(?:i(?: am|'m) )?(?:(?:just|still) )?thinking(?: (?:it|that) through)?|"
    r"(?:give me|just) a (?:second|moment)|"
    r"(?:thank you|thanks)(?: very much)?|(?:that's|that is) (?:nice|good)|"
    r"(?:i(?: am|'m) )?(?:fine|good|all right)(?: thank you| thanks)?)"
)
FILLER_WORDS = frozenset("ah alright cool great hmm mm nice okay ok right so sure uh um well yeah yep".split())
FUNCTION_WORDS = frozenset(
    "a an and are as at be but can could did do does for had has have how i if in is it me my "
    "of on or our she that the their them then there they this to was we were what when where "
    "which who will with would you your".split()
)
QUESTION_START = re.compile(
    r"[\W_]*(?:(?:and|so|uh|um|well)\b[\W_]+)*"
    r"(?:who|what|when|where|which|why|how|can|could|would|do|did|does|is|are|have)\b", re.I
)


def _substance(text):
    tokens = re.findall(r"[^\W_]+(?:'[^\W_]+)?", text.casefold().replace("’", "'"))
    words = [word for word in tokens if word not in FILLER_WORDS]
    if any(SOCIAL.fullmatch(" ".join(phrase)) for phrase in (tokens, words)):
        return 0
    return len({word for word in words if word not in FUNCTION_WORDS and word not in {"no", "yes"}})


def _excerpt(turn):
    spoken = turn["text"].strip()
    if len(spoken) <= 155:
        return spoken, spoken
    head = spoken[:155]
    quote = head.rstrip()
    if not (head[-1].isspace() or spoken[155].isspace()):
        quote = re.sub(r"\s+\S+$", "", quote).rstrip() or quote
    return quote, quote + "…"


def conversation_recap(turns, cited, *, complete):
    if not turns:
        return "No complete spoken turns were available to review.", []
    speakers = {turn["speaker"] for turn in turns.values()}
    if len(speakers) == 1:
        who = "your side" if "student" in speakers else "the patient’s side"
        return f"Only {who} of the conversation was available to review.", []

    dialogue = list(turns.values())
    substance = [_substance(turn["text"]) for turn in dialogue]
    exchanges = [(i, i + 1) for i, (learner, patient) in enumerate(zip(dialogue, dialogue[1:]))
                 if learner["speaker"] == "student" and patient["speaker"] == "patient"
                 and substance[i] > 0 and substance[i + 1] > 0]

    def relevance(indices):
        return (sum(dialogue[i]["id"] in cited for i in indices),
                sum(min(substance[i], 10) for i in indices), indices[0])

    chosen = sorted(exchanges, key=relevance, reverse=True)[:2]
    if not chosen:
        # Keep useful remarks from each side without pairing a greeting or implying a reply.
        for speaker in ("student", "patient"):
            candidates = [(i,) for i, turn in enumerate(dialogue)
                          if turn["speaker"] == speaker and substance[i] > 0]
            if candidates:
                chosen.append(max(candidates, key=relevance))

    start = [] if complete else ["This recap covers the saved part of the call."]
    if not chosen:
        return " ".join(start + ["The dialogue available for review contains few details."]), []
    evidence = []
    for group in sorted(chosen):
        for offset, index in enumerate(group):
            turn = dialogue[index]
            quote, excerpt = _excerpt(turn)
            if turn["speaker"] == "patient":
                lead = "The patient replied" if offset and complete else "The patient said"
            elif "?" in quote or QUESTION_START.match(quote):
                lead = "You asked"
            else:
                lead = "You said"
            punctuation = "" if excerpt[-1] in ".?!…" else "."
            start.append(f"{lead}, “{excerpt}”{punctuation}")
            evidence.append({"turn_id": turn["id"], "quote": quote})
    return " ".join(start), evidence


def practice_focus(summary_evidence, objectives, results, mode):
    if mode == "exam" or not summary_evidence:
        return None
    statuses = {str(result["objective_id"]): result["status"] for result in results}
    if {"partly_demonstrated", "not_observed"}.intersection(statuses.values()):
        return None
    focus = next((obj["public_focus"] for obj in objectives
                  if statuses.get(str(obj["id"])) == "cannot_assess"), None)
    return f"For your next practice, focus on this goal. {focus}" if focus else None
