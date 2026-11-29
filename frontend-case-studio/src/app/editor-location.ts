import { z } from "zod"
import { scenarioSections } from "../features/assignment/model"
import type { PathDraft } from "../lib/contracts"

const key = "aveliusStudioEditor"
const storageKey = "avelius.studio.editor-location"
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
const entry = z.object({ entryId: z.guid(), owner, editor })
type EditorOwner = z.infer<typeof owner>
export type EditorLocation = z.infer<typeof editor>

export function readEditorLocation(current: EditorOwner) {
  try {
    const saved = entry.safeParse(JSON.parse(sessionStorage.getItem(storageKey) ?? "null"))
    if (saved.success && saved.data.entryId === window.history.state?.[key] &&
      saved.data.owner.mode === current.mode && saved.data.owner.subject === current.subject) return saved.data.editor
  } catch { /* Editor restoration is optional when tab storage is unavailable. */ }
  return null
}

export function writeEditorLocation(current: EditorOwner, location: EditorLocation | null) {
  try {
    if (!location) {
      // Clearing the tab value also works while the browser is traversing history.
      sessionStorage.removeItem(storageKey)
      return
    }
    const state = { ...window.history.state }
    const existing = z.guid().safeParse(state[key])
    const entryId = existing.success ? existing.data : crypto.randomUUID()
    if (!existing.success) window.history.replaceState({ ...state, [key]: entryId }, "")
    sessionStorage.setItem(storageKey, JSON.stringify({ entryId, owner: current, editor: location }))
  } catch { /* The editor can still open when tab storage is unavailable. */ }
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
