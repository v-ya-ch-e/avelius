import { orderStepsByLesson, type CaseSource, type Character, type DraftView, type FieldIssue, type PathDraft, type Step } from "../../lib/contracts"
import { defaultConversationTask, isEmptyCase, type ScenarioSection } from "../assignment/model"

export type PendingStepEdit = { opened: DraftView; pending: PathDraft; stepId: string; reassignedStepIds?: string[] }

export function startEdit(opened: DraftView, stepId: string | null, lessonId: string | undefined): PendingStepEdit {
  if (stepId) return { opened, pending: opened.draft, stepId }
  const lesson = opened.draft.lessons.find(l => l.id === lessonId) ?? opened.draft.lessons[0]
  if (!lesson) throw new Error("Add a lesson before creating a step.")
  const step: Step = {
    id: crypto.randomUUID(), lesson_id: lesson.id, title: "", mode: "practice", topic: "Practice",
    task: defaultConversationTask, estimated_minutes: 5,
    case_id: null, character_id: null, character_revision: null, difficulty_override: null, objectives: [],
  }
  return { opened, pending: orderStepsByLesson({ ...opened.draft, steps: [...opened.draft.steps, step] }), stepId: step.id }
}

export function asPractice(step: Step): Step {
  return { ...step, mode: "practice", task: defaultConversationTask, objectives: [] }
}

function assignCase(step: Step, source?: CaseSource): Step {
  const facts = new Set(source?.facts.map(fact => fact.id))
  const reactions = new Set(source?.reactions.map(reaction => reaction.id))
  return {
    ...step, case_id: source?.id ?? null,
    objectives: step.objectives.map(objective => ({
      ...objective,
      fact_ids: objective.fact_ids.filter(id => facts.has(id)),
      reaction_ids: objective.reaction_ids.filter(id => reactions.has(id)),
    })),
  }
}

export function deleteCase(draft: PathDraft, caseId: string): PathDraft {
  return {
    ...draft,
    cases: draft.cases.filter(source => source.id !== caseId),
    steps: draft.steps.map(step => step.case_id === caseId ? assignCase(step) : step),
  }
}

export function discardEmptyCases(edit: PendingStepEdit): PendingStepEdit {
  const savedIds = new Set(edit.opened.draft.cases.map(source => source.id))
  const emptyIds = new Set(edit.pending.cases.filter(source => !savedIds.has(source.id) && isEmptyCase(source)).map(source => source.id))
  if (!emptyIds.size) return edit

  const cases = edit.pending.cases.filter(source => !emptyIds.has(source.id))
  const steps = edit.pending.steps.map(step => {
    if (!step.case_id || !emptyIds.has(step.case_id)) return step
    const savedCaseId = edit.opened.draft.steps.find(saved => saved.id === step.id)?.case_id
    return assignCase(step, cases.find(source => source.id === savedCaseId))
  })
  return { ...edit, pending: { ...edit.pending, cases, steps } }
}

export function reconcileReassignedCaseLinks({ pending, reassignedStepIds }: PendingStepEdit): PathDraft {
  if (!reassignedStepIds?.length) return pending
  const reassigned = new Set(reassignedStepIds)
  const cases = new Map(pending.cases.map(source => [source.id, source]))
  const steps = pending.steps.map(step => {
    if (!reassigned.has(step.id)) return step
    if (step.case_id === null) return assignCase(step)
    const source = cases.get(step.case_id)
    return source ? assignCase(step, source) : step
  })
  return { ...pending, steps }
}

export function changedAssignments(draft: PathDraft, characters: Character[]) {
  return draft.steps.flatMap(step => {
    const current = characters.find(c => c.id === step.character_id)
    return current && current.revision !== step.character_revision ? [{step, current}] : []
  })
}

export function locateIssue(issue: FieldIssue, draft: PathDraft, fallbackId: string) {
  const [, , collection, index, field, nestedIndex, nestedKey] = issue.path.split("/")
  const rowIndex = Number(index)
  const source = collection === "cases" ? draft.cases[rowIndex] : undefined
  const caseSteps = source ? draft.steps.filter(step => step.case_id === source.id) : []
  const step = collection === "steps" ? draft.steps[rowIndex] : caseSteps.find(step => step.id === fallbackId) ?? caseSteps[0]
  if (source && !step) return {
    stepId: fallbackId, focusId: "assignment-case_id", section: "brief" as const, nestedLabel: undefined,
    label: source.public_situation.trim() || `Untitled case ${rowIndex + 1}`,
  }
  const ordinal = Number(nestedIndex)
  const objective = field === "objectives" && step ? step.objectives[ordinal] : null
  const sectionByField: Partial<Record<string, ScenarioSection>> = {
    public_situation: "brief", case_id: "brief", estimated_minutes: "brief", task: "brief",
    opening: "patient", situation: "patient", missing_detail_reply: "patient", required_patient_name: "patient",
    facts: "facts", reactions: "facts", objectives: "assessment",
  }
  const section = sectionByField[field] ?? null
  const references = !nestedKey || nestedKey === "fact_ids" || nestedKey === "reaction_ids"
  const focusByField: Partial<Record<string, string>> = {
    title:"step-title", lesson_id:"step-lesson-context", character_id:"step-character", character_revision:"step-character",
    difficulty_override:"step-difficulty", mode:"step-mode",
    objectives: objective ? `objective-${objective.id}${references ? "-references" : ""}` : "step-objectives",
    facts: source?.facts[ordinal] && `assignment-fact-${source.facts[ordinal].id}`,
    reactions: source?.reactions[ordinal] && `assignment-reaction-${source.reactions[ordinal].id}`,
  }
  const focusId = focusByField[field] ?? (section ? `assignment-${field}` : "step-assignment")
  const fieldLabels: Record<string,string> = {
    public_focus: step?.mode === "exam" ? "Private criterion" : "Public practice focus",
    demonstrated:"Full credit", partly_demonstrated:"Partial credit",
    opportunity:"When this can be assessed", clinician_truth:"Clinician-only truth", patient_wording:"Patient’s own words",
    approaches:"Questions that allow disclosure", boundaries:"Disclosure boundaries",
    trigger:"When this happens", response:"Patient response", knowledge:"Patient knowledge", disclosure:"Disclosure",
  }
  return { stepId: step?.id ?? fallbackId, focusId, section,
    nestedLabel:fieldLabels[nestedKey], label:[step?.title || "Draft",field === "lesson_id" ? "Lesson" : field?.replaceAll("_"," "),nestedKey?.replaceAll("_"," ")].filter(Boolean).join(" · ") }
}

export function conflictValue(source: PathDraft, pointer: string) {
  let value: unknown = source
  for (const key of pointer.split("/").slice(2)) {
    if (key === "order" && Array.isArray(value)) {
      return value.map(row => row.title ?? row.public_focus ?? row.id).join(", ")
    }
    value = Array.isArray(value) ? value.find(row => row.id === key)
      : value && typeof value === "object" ? (value as Record<string,unknown>)[key] : undefined
  }
  if (value === null || value === undefined) return "Absent"
  return typeof value === "object" ? JSON.stringify(value, null, 2) : String(value)
}
