import { orderStepsByLesson, type Character, type DraftView, type FieldIssue, type Objective, type PathDraft, type Step } from "@/lib/contracts"

export type PendingStepEdit = { opened: DraftView; pending: PathDraft; stepId: string }

export function startEdit(opened: DraftView, stepId: string | null, lessonId: string | undefined): PendingStepEdit {
  if (stepId) return { opened, pending: opened.draft, stepId }
  const lesson = opened.draft.lessons.find(l => l.id === lessonId) ?? opened.draft.lessons[0]
  if (!lesson) throw new Error("Add a lesson before creating a step.")
  const step: Step = {
    id: crypto.randomUUID(), lesson_id: lesson.id, title: "", mode: "practice", topic: "Opening a call",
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
    title:"step-title", topic:"step-topic", lesson_id:"step-lesson-context", character_id:"step-character", character_revision:"step-character",
    difficulty_override:"step-difficulty",
  }
  const assignmentFields = new Set(["public_situation","opening","situation","missing_detail_reply","required_patient_name","case_id","estimated_minutes","task"])
  const focusId = mainFields[field] || (assignmentFields.has(field) ? "assignment-"+field :
    objective ? "objective-"+objective.id : "step-assignment")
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

export const templates = {
  "Open and listen": {
    public_focus:"Invite the patient to explain what brings them in.",
    demonstrated:"Use an open invitation and give the patient room to describe their concern.",
    partly_demonstrated:"Invite the concern but narrow the discussion before the patient can finish.",
    opportunity:"The learner opens the conversation with the patient.",
  },
  "Clarify and summarize": {
    public_focus:"Clarify one detail and check your summary with the patient.",
    demonstrated:"Follow up on a detail the patient shares, then check whether a summary captures their meaning.",
    partly_demonstrated:"Ask a relevant follow-up or offer a summary without checking it.",
    opportunity:"The patient describes an experience the learner can follow up on.",
  },
  "Confirm next steps": {
    public_focus:"Check what the patient understands about the agreed next step.",
    demonstrated:"Invite the patient to explain the next step in their own words and respond to their understanding.",
    partly_demonstrated:"Ask whether the next step makes sense without exploring the patient's understanding.",
    opportunity:"A next step has been discussed with the patient.",
  },
  "Acknowledge concern": {
    public_focus:"Acknowledge the concern the patient expresses.",
    demonstrated:"Recognize the specific concern and invite the patient to say more about it.",
    partly_demonstrated:"Acknowledge a feeling without connecting it to the patient's concern.",
    opportunity:"The patient expresses a concern.",
  },
} satisfies Record<string, Pick<Objective,"public_focus"|"demonstrated"|"partly_demonstrated"|"opportunity">>

export type TemplateName = keyof typeof templates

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
