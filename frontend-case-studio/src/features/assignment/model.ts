import type { CaseSource } from "../../lib/contracts"

export const scenarioSections = ["brief", "patient", "facts", "assessment", "preview"] as const
export type ScenarioSection = (typeof scenarioSections)[number]
export type ScenarioLocation = { section: ScenarioSection; stepId?: string }

export const defaultConversationTask = "Begin a conversation with the assigned patient."

const defaultOpening = "The patient is ready to explain their concern when asked."
const defaultMissingDetailReply = "I’m not sure."

export function newCase(): CaseSource {
  return {
    id: crypto.randomUUID(), revision: 1,
    public_situation: "", situation: "", opening: defaultOpening,
    missing_detail_reply: defaultMissingDetailReply, required_patient_name: null,
    facts: [], reactions: [],
  }
}

export function isEmptyCase(source: CaseSource) {
  const opening = source.opening.trim()
  const reply = source.missing_detail_reply.trim()
  const hasFacts = source.facts.some(fact =>
    fact.knowledge !== "known" || fact.disclosure !== "when_asked" ||
    [fact.patient_wording, fact.clinician_truth, ...fact.approaches, ...fact.boundaries].some(value => value.trim()),
  )
  const hasReactions = source.reactions.some(reaction => reaction.trigger.trim() || reaction.response.trim())
  return !source.public_situation.trim() && !source.situation.trim() && !source.required_patient_name?.trim() &&
    (!opening || opening === defaultOpening) && (!reply || reply === defaultMissingDetailReply) &&
    !hasFacts && !hasReactions
}
