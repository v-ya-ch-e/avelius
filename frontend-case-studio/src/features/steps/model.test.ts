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
    expect(target).toMatchObject({ stepId: exam.id, focusId: "step-objectives", section: "assessment" })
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
      focusId: `objective-${objectiveId}`, nestedLabel: "Partial credit", section: "assessment",
    })
    expect(locateIssue(issue(path), saved.draft, exam.id).focusId).toBe(`objective-${objectiveId}-references`)
  })

  it("opens the exact fact in a case shared with the active step", () => {
    const [practice, secondStep] = saved.draft.steps
    const caseIndex = saved.draft.cases.findIndex(row => row.id === practice.case_id)
    const fact = saved.draft.cases[caseIndex].facts[0]
    const draft = { ...saved.draft, steps: [practice, { ...secondStep, case_id: practice.case_id }] }

    expect(locateIssue(issue(`/draft/cases/${caseIndex}/facts/0/approaches`), draft, secondStep.id)).toMatchObject({
      stepId: secondStep.id, section: "facts", focusId: `assignment-fact-${fact.id}`, nestedLabel: "Questions that allow disclosure",
    })
    expect(locateIssue(issue(`/draft/cases/${caseIndex}/opening`), draft, secondStep.id)).toMatchObject({
      section: "patient", focusId: "assignment-opening",
    })
    expect(locateIssue(issue("/draft/steps/1/estimated_minutes"), draft, secondStep.id)).toMatchObject({
      section: "brief", focusId: "assignment-estimated_minutes",
    })
  })
})
