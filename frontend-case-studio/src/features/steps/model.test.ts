import { describe, expect, it } from "vitest"
import { incomplete, saved } from "../../../tests/fixtures/studio"
import { locateIssue } from "./model"

function issue(path: string) {
  return { path, code: "invalid_draft", message: "Review this field." }
}

describe("assessment issue routing", () => {
  it("takes an exam with no criteria to the add control", () => {
    const exam = incomplete.draft.steps[0]
    const target = locateIssue(issue("/draft/steps/0/objectives"), incomplete.draft, exam.id)
    expect(target).toMatchObject({ stepId: exam.id, focusId: "step-objectives" })
  })

  it("targets a saved exam criterion and its scoring fields", () => {
    const examIndex = saved.draft.steps.length - 1
    const exam = saved.draft.steps[examIndex]
    const objectiveId = exam.objectives[0].id
    const path = `/draft/steps/${examIndex}/objectives/0`

    expect(locateIssue(issue(`${path}/public_focus`), saved.draft, exam.id)).toMatchObject({
      stepId: exam.id, focusId: `objective-${objectiveId}`, nestedLabel: "Private criterion",
    })
    expect(locateIssue(issue(`${path}/partly_demonstrated`), saved.draft, exam.id)).toMatchObject({
      focusId: `objective-${objectiveId}`, nestedLabel: "Partial evidence",
    })
    expect(locateIssue(issue(path), saved.draft, exam.id).focusId).toBe(`objective-${objectiveId}-references`)
  })
})
