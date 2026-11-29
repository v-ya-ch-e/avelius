import { orderStepsByLesson, type Character, type DraftView, type FieldIssue, type PathDraft, type Step } from "../../lib/contracts"

export type PendingStepEdit = { opened: DraftView; pending: PathDraft; stepId: string }

export function startEdit(opened: DraftView, stepId: string | null, lessonId: string | undefined): PendingStepEdit {
  if (stepId) return { opened, pending: opened.draft, stepId }
  const lesson = opened.draft.lessons.find(l => l.id === lessonId) ?? opened.draft.lessons[0]
  if (!lesson) throw new Error("Add a lesson before creating a step.")
  const step: Step = {
    id: crypto.randomUUID(), lesson_id: lesson.id, title: "", mode: "practice", topic: "Practice",
    task: "Begin a conversation with the assigned patient.", estimated_minutes: 5,
    case_id: null, character_id: null, character_revision: null, difficulty_override: null, objectives: [],
  }
  return { opened, pending: orderStepsByLesson({ ...opened.draft, steps: [...opened.draft.steps, step] }), stepId: step.id }
}

export function asPractice(step: Step): Step {
  return { ...step, mode: "practice", task: "Begin a conversation with the assigned patient.", objectives: [] }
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
  const step = collection === "steps" ? draft.steps[rowIndex] :
    collection === "cases" ? draft.steps.find(s => s.case_id === draft.cases[rowIndex]?.id) : null
  const ordinal = Number(nestedIndex)
  const objective = field === "objectives" && step ? step.objectives[ordinal] : null
  const mainFields: Record<string,string> = {
    title:"step-title", lesson_id:"step-lesson-context", character_id:"step-character", character_revision:"step-character",
    difficulty_override:"step-difficulty",
  }
  const assignmentFields = new Set(["public_situation","opening","situation","missing_detail_reply","required_patient_name","case_id","estimated_minutes","task"])
  const references = !nestedKey || nestedKey === "fact_ids" || nestedKey === "reaction_ids"
  const assessmentId = objective ? `objective-${objective.id}${references ? "-references" : ""}` : "step-objectives"
  const focusId = mainFields[field] || (assignmentFields.has(field) ? "assignment-"+field :
    field === "objectives" ? assessmentId : "step-assignment")
  const fieldLabels: Record<string,string> = {
    public_focus: step?.mode === "exam" ? "Private criterion" : "Public practice focus",
    demonstrated:"Observable action for full evidence", partly_demonstrated:"Partial evidence",
    opportunity:"Opportunity to demonstrate", clinician_truth:"Clinician-only truth", patient_wording:"Patient’s own words",
    approaches:"Allowed approaches (one per line)", boundaries:"Disclosure boundaries (one per line)",
    trigger:"When this happens", response:"Patient response", knowledge:"Patient knowledge", disclosure:"Disclosure",
  }
  return { stepId: step?.id ?? fallbackId, focusId,
    group: field === "facts" ? `Fact ${ordinal+1}` : field === "reactions" ? `Reaction ${ordinal+1}` : undefined,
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
