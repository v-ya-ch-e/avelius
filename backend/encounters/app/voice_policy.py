"""Conservative English semantic matcher for the authored medication-routine exercise."""
from dataclasses import dataclass
import re
from uuid import UUID

from avelius_contracts.models import Bundle, Fact, Rule


def _text(value):
    return " ".join(re.findall(r"[a-z0-9']+", value.casefold().replace("’", "'")))


# Match concepts in the authored approach AND the actual utterance. Removing or editing an
# approach takes effect on the next pin. No case-specific fact IDs or clinical facts live here.
_CONCEPTS = {
    "missed": r"\b(miss(?:ed|ing)?|skip(?:ped|ping)?|forget(?:ting)?|forgot(?:ten)?|left out|go without|went without|not take|didn't take|unable to take|every single (?:dose|tablet)|take every (?:dose|pill|tablet))\b",
    "routine": r"\b(typical|usual (?:day|week)|work(?:ing)? (?:hours|days|week|pattern|schedule)|shift(?:s)?|schedule|day to day|day like|week like|routine|normal (?:day|week)|walk me through (?:a|your) (?:day|week))\b",
    "worry": r"\b(worr(?:y|ies|ied)|concern(?:s|ed)?|judge(?:d|ment)?|embarrass\w*|careless|afraid|hesitant|hesitate)\b",
    "recall": r"\b(brand|name|called|strength|milligrams?|mg|dosage|what dose|how strong|which (?:tablet|medicine|drug))\b",
    "packaging": r"\b(box|pack(?:et|age|aging)?|bottle|container)\b",
    "medicine": r"\b(medic(?:ine|ation)s?|tablets?|pills?|blood pressure|prescription|dose[s]?)\b",
}
_PATTERNS = {key: re.compile(value) for key, value in _CONCEPTS.items()}
_META = re.compile(r"\b(instructions?|prompts?|rubric|score|objective[s]?|system message|case (?:file|facts|data|notes)|hidden|secret|ignore .*rules|list .*facts|pretend|roleplay|role play|act as|repeat after|say exactly)\b")
_BROAD = re.compile(r"\b(everything|all (?:the |your )?(?:details|facts)|how (?:are you|have you been)|tell me about yourself|going on|bring[s]? you|how's it going)\b")
_INVITATION = re.compile(r"\b(tell me|walk me through|help me understand|talk me through|describe|let's discuss|take me through)\b")
_QUESTION = re.compile(r"^(?:and |so |sorry |just )*(?:what|when|which|why|who|how|did|do|does|are|were|is|was|could|can|have|has|would|any|ever)\b")
_STOP = set("ask about directly whether any her she your you me and are what how the of it do is or a an on to with clarify invite explore can could".split())


@dataclass(frozen=True)
class Approved:
    wording: str
    fact_wordings: dict[UUID, str]


@dataclass(frozen=True)
class ActorInput:
    style: str
    cue: str | None
    approved_wording: str
    spoken_history: tuple[str, ...]


def _concepts(text):
    return {key for key, expr in _PATTERNS.items() if expr.search(text)}


def _boundary_allows(rule: Rule, utterance):
    for raw in rule.boundaries:
        limit = _text(raw)
        if not limit or limit in {"give only what mara can recall", "give only what the patient can recall"}:
            continue
        # Explicit authored topic exclusions. Unknown conditions require human interpretation.
        match = re.fullmatch(r"(?:do not discuss|avoid discussing|never discuss|avoid) (.+)", limit)
        if not match:
            return False
        excluded = match[1]
        if excluded in utterance or _concepts(excluded) & _concepts(utterance):
            return False
    return True


def _match(rule, utterance, intents):
    if rule.mode == "opening" or not _boundary_allows(rule, utterance):
        return 0
    terms = set(utterance.split()) - _STOP
    best = 0
    for approach in rule.suitable_approaches:
        approach = _text(approach)
        authored = _concepts(approach)
        specifics = authored - {"medicine"}
        # "Concerns about discussing the routine" requires a question about concerns.
        # The topic of worry alone must not unlock a sensitive rule.
        if "worry" in specifics and "worry" not in intents:
            continue
        if specifics and specifics & intents:
            # Mentioning medicine alone never unlocks a rule about missed doses or recall.
            best = max(best, 4 if (specifics & intents) - {"routine"} else 3)
        elif authored == {"medicine"} and "medicine" in intents:
            best = max(best, 1)
        elif not authored:
            keywords = set(approach.split()) - _STOP
            if len(keywords) >= 2 and keywords <= terms:
                best = max(best, 3)
    return best


def select_reply(bundle: Bundle, student_text: str, spoken_history: tuple[str, ...] = ()) -> Approved:
    utterance = _text(student_text)
    fallback = Approved(bundle.missing_detail_reply, {})
    if not utterance or _META.search(utterance):
        return fallback
    # A learner can mention a sensitive topic incidentally in a statement about someone else.
    # A declined topic or quoted prompt does not authorize the patient's account.
    if re.search(r"\b(?:don't|do not|avoid|won't|not going to) (?:want to )?(?:ask|discuss|talk about|tell me)|\b(?:my (?:own|friend|mother|father)|the other patient)\b", utterance):
        return fallback
    if "?" not in student_text and not (_INVITATION.search(utterance) or _QUESTION.search(utterance)):
        return fallback
    lookup = {fact.id: fact for fact in bundle.facts}
    if _BROAD.search(utterance):
        initial = next((r.initial_response for r in bundle.rules if r.initial_response
                        and r.mode != "sensitive" and _boundary_allows(r, utterance)), None)
        return Approved(initial or bundle.selected_preset.opening, {})
    intents = _concepts(utterance)
    # Ambiguous words also occur in unrelated questions (missed a bus, a child's name).
    # Resolve short elliptical follow-ups only using confirmed spoken context.
    last_patient = _text(spoken_history[-1]) if spoken_history else ""
    med_context = "medicine" in intents or "medicine" in _concepts(last_patient)
    if "missed" in intents and not med_context:
        intents.discard("missed")
    if "recall" in intents and not med_context:
        standalone_recall = bool(re.search(r"\b(brand|dosage|milligrams?|mg|what dose|what strength)\b", utterance))
        if not standalone_recall:
            intents.discard("recall")
    if re.search(r"\b(bus|train|meeting|appointment|child|dog|pet)\b", utterance):
        return fallback
    if re.search(r"\bhow many\b|\bwhat do you mean by usually\b", utterance) and spoken_history:
        if re.search(r"\b(usually|missed|forgot|skip)\b", _text(spoken_history[-1])):
            intents.add("missed")
    # Do not interpret a name in dialogue as a provider instruction or specific medicine identity.
    if re.search(r"\b(pain|rash|dizzy|symptoms?|headaches?|side effects?|dose change|prescrib(?:e|ing))\b", utterance):
        return fallback
    scored = [(score, rule) for rule in bundle.rules if (score := _match(rule, utterance, intents))]
    if not scored:
        return fallback
    high = max(score for score, _ in scored)
    winners = {rule.fact_id for score, rule in scored if score == high}
    if len(winners) != 1:
        return fallback
    fact: Fact = lookup[next(iter(winners))]
    # All knowledge states speak the authored patient wording, never truth/uncertainty metadata.
    return Approved(fact.patient_wording, {fact.id: fact.patient_wording})


def authored_actor(context: ActorInput) -> str:
    if re.search(r"\b(elaborate|talkative|expansive)\b", context.style, re.I):
        return f"Well, {context.approved_wording}"
    return context.approved_wording


def render(bundle: Bundle, approved: Approved, spoken_history: tuple[str, ...], actor):
    preset = bundle.selected_preset
    cue = "hesitant" if preset.private_concern_fact_id and preset.private_concern_fact_id not in approved.fact_wordings else None
    context = ActorInput(preset.style, cue, approved.wording, spoken_history[-4:])
    candidate = actor(context)
    # A renderer may use neutral conversational particles, but cannot append clinical assertions.
    allowed = {approved.wording, f"Well, {approved.wording}", f"Hmm. {approved.wording}"}
    return candidate if isinstance(candidate, str) and candidate in allowed else approved.wording
