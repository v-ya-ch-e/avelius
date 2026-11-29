import { afterEach, expect, it, vi } from "vitest"
import { incomplete, saved, workspace } from "../../tests/fixtures/studio"
import { readEditorLocation, stepEditorLocation, writeEditorLocation, type EditorLocation } from "./editor-location"

const educator = { mode: "account", subject: workspace.educator_id } as const
const step = saved.draft.steps[0]
const editor = {
  kind: "step", pathId: saved.path_id, stepId: step.id, scenario: { section: "assessment" },
} satisfies EditorLocation

afterEach(() => vi.unstubAllGlobals())

it("stores the editor and section for one educator and history entry", () => {
  const routingState = { router: { route: "/builder/" } }
  const history = { state: routingState, replaceState(state: typeof routingState) { this.state = state } }
  vi.stubGlobal("window", { history })
  const storage = new Map<string, string>()
  vi.stubGlobal("sessionStorage", {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
    removeItem: (key: string) => storage.delete(key),
  })
  writeEditorLocation(educator, editor)
  const restoredState = history.state
  expect(history.state.router).toEqual(routingState.router)
  expect(readEditorLocation(educator)).toEqual(editor)
  expect(readEditorLocation({ ...educator, subject: "other" })).toBeNull()
  expect(readEditorLocation({ ...educator, mode: "legacy" })).toBeNull()

  history.state = routingState
  expect(readEditorLocation(educator)).toBeNull()
  history.state = restoredState
  writeEditorLocation(educator, { ...editor, scenario: undefined })
  expect(readEditorLocation(educator)).toEqual({ ...editor, scenario: undefined })
  writeEditorLocation(educator, null)
  expect(readEditorLocation(educator)).toBeNull()
  expect(history.state).toBe(restoredState)
  expect(storage.size).toBe(0)
})

it("restores a step or its add form only if the course and target still exist", () => {
  expect(stepEditorLocation(editor, saved.path_id, saved.draft)).toEqual(editor)
  expect(stepEditorLocation(editor, incomplete.path_id, saved.draft)).toBeNull()
  const afterDeletion = { ...saved.draft, steps: saved.draft.steps.filter(candidate => candidate.id !== step.id) }
  expect(stepEditorLocation(editor, saved.path_id, afterDeletion)).toBeNull()
  const add = { ...editor, stepId: null, lessonId: step.lesson_id }
  expect(stepEditorLocation(add, saved.path_id, afterDeletion)).toEqual(add)
  expect(stepEditorLocation(add, saved.path_id, { ...afterDeletion, lessons: [] })).toBeNull()
  expect(stepEditorLocation({ ...add, scenario: { section: "facts", stepId: step.id } }, saved.path_id, afterDeletion))
    .toEqual({ ...add, scenario: undefined })
})
