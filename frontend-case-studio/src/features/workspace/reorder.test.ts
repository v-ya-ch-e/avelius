import { describe, expect, it } from "vitest"
import { saved } from "../../../tests/fixtures/studio"
import { flattenCourseDraft } from "../../lib/api/legacy-courses"
import { originalPosition, reorderDraft, sortPositions } from "./reorder"

const draft = saved.draft
const [first, second] = draft.lessons
const [mara, leyla, exam] = draft.steps

describe("reorder course draft", () => {
  it("moves lessons and keeps the exam at the end in the final lesson", () => {
    const moved = reorderDraft(draft, { kind: "lesson", id: first.id }, { lessonId: null, index: 1 })!
    expect(moved.lessons).toEqual([second, first])
    expect(moved.steps).toEqual([leyla, mara, { ...exam, lesson_id: first.id }])
    expect(flattenCourseDraft(moved).steps.map(step => step.clinical_area)).toEqual([second.title, first.title, first.title])
    expect(draft.steps.at(-1)).toBe(exam)
  })

  it("moves a practice step into an empty lesson without modifying its case or rubric", () => {
    const empty = { id: crypto.randomUUID(), title: "Additional practice" }
    const withEmpty = { ...draft, lessons: [first, empty, second] }
    const item = { kind: "step", id: mara.id } as const
    const target = { lessonId: empty.id, index: 0 }
    expect(sortPositions(withEmpty, item)).toContainEqual(target)
    const moved = reorderDraft(withEmpty, item, target)!
    expect(moved.steps).toEqual([{ ...mara, lesson_id: empty.id }, leyla, exam])
    expect(moved.cases).toBe(draft.cases)
    expect(moved.lessons).toEqual(withEmpty.lessons)
  })

  it("inserts at the chosen position within a lesson and before an exam at the end", () => {
    const item = { kind: "step", id: mara.id } as const
    const inFinal = reorderDraft(draft, item, { lessonId: second.id, index: 0 })!
    expect(inFinal.steps.map(step => step.id)).toEqual([mara.id, leyla.id, exam.id])
    expect(originalPosition(inFinal, item)).toEqual({ lessonId: second.id, index: 0 })
    const moved = reorderDraft(inFinal, item, { lessonId: second.id, index: 1 })!
    expect(moved.steps.map(step => step.id)).toEqual([leyla.id, mara.id, exam.id])
    expect(reorderDraft(inFinal, item, { lessonId: second.id, index: 2 })).toBeNull()
  })

  it("rejects a missing target, unchanged order and dragging the exam", () => {
    const item = { kind: "step", id: mara.id } as const
    expect(reorderDraft(draft, item, { lessonId: "missing", index: 0 })).toBeNull()
    expect(reorderDraft(draft, item, { lessonId: first.id, index: 0 })).toBeNull()
    expect(reorderDraft(draft, { kind: "step", id: exam.id }, { lessonId: first.id, index: 0 })).toBeNull()
  })
})
