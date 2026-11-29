import { z } from "zod"
import { scenarioSections } from "../features/assignment/model"
import type { PathDraft } from "../lib/contracts"

const key = "aveliusStudioEditor"
const owner = z.object({ mode: z.enum(["account", "legacy"]), subject: z.string() })
const scenario = z.object({ section: z.enum(scenarioSections), stepId: z.guid().optional() })
const stepLocation = z.object({
  kind: z.literal("step"),
  pathId: z.guid(),
  stepId: z.guid().nullable(),
  lessonId: z.guid().optional(),
  scenario: scenario.optional(),
})
const editor = z.discriminatedUnion("kind", [
  stepLocation,
  z.object({ kind: z.literal("course-details"), pathId: z.guid(), source: z.enum(["catalogue", "builder"]) }),
  z.object({ kind: z.literal("character"), characterId: z.guid().nullable() }),
])
const entry = z.object({ owner, editor })
type EditorOwner = z.infer<typeof owner>
export type EditorLocation = z.infer<typeof editor>

export function readEditorLocation(current: EditorOwner) {
  const saved = entry.safeParse(window.history.state?.[key])
  if (saved.success && saved.data.owner.mode === current.mode && saved.data.owner.subject === current.subject) {
    return saved.data.editor
  }
  return null
}

export function writeEditorLocation(current: EditorOwner, location: EditorLocation | null) {
  const state = { ...window.history.state }
  if (location) state[key] = { owner: current, editor: location }
  else if (key in state) delete state[key]
  else return
  window.history.replaceState(state, "")
}

export function stepEditorLocation(location: EditorLocation | null, pathId: string, draft: PathDraft) {
  if (location?.kind !== "step" || location.pathId !== pathId) return null
  const exists = location.stepId
    ? draft.steps.some(step => step.id === location.stepId)
    : draft.lessons.some(lesson => lesson.id === location.lessonId)
  if (!exists) return null
  const alternate = location.scenario?.stepId
  return alternate && !draft.steps.some(step => step.id === alternate)
    ? { ...location, scenario: undefined }
    : location
}
