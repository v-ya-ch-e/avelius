import { describe, expect, it } from "vitest"
import { saved } from "../../../tests/fixtures/studio"
import { orderStepsByLesson } from "../../lib/contracts"
import { applyLessonEdits } from "./lesson-edit"

describe("applyLessonEdits", () => {
  const [first, last] = saved.draft.lessons

  it("keeps current order and untouched details when saving a reviewed draft", () => {
    const latest = orderStepsByLesson({
      ...saved.draft,
      lessons: [last, { ...first, description: "Updated learner prerequisites" }],
      steps: saved.draft.steps.map(step => step.mode === "exam" ? { ...step, lesson_id: first.id } : step),
    })

    const result = applyLessonEdits(latest, first.id, { title: " Revised lesson " })
    expect(result.lessons).toEqual([last, { ...first, title: "Revised lesson", description: "Updated learner prerequisites" }])
    expect(result.steps).toEqual(latest.steps)
  })

  it("keeps the latest title and submits an explicit description clear", () => {
    const latest = { ...saved.draft, lessons: [{ ...first, title: "New saved title", description: "Old description" }, last] }
    const result = applyLessonEdits(latest, first.id, { description: " " })
    expect(result.lessons[0]).toEqual({ id: first.id, title: "New saved title", description: "" })
  })

  it("uses the same lesson identity when a previously unconfirmed add appears in a refreshed draft", () => {
    const id = "00000000-0000-4000-8000-000000000009"
    const created = applyLessonEdits(saved.draft, id, { title: "New lesson" })
    expect(created.lessons.map(lesson => lesson.id)).toEqual([first.id, id, last.id])

    const retried = applyLessonEdits(created, id, { description: "Learner prerequisites" })
    expect(retried.lessons.map(lesson => lesson.id)).toEqual([first.id, id, last.id])
    expect(retried.lessons[1]).toEqual({ id, title: "New lesson", description: "Learner prerequisites" })
  })
})
