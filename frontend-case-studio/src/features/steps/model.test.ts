import { describe, expect, it } from "vitest"
import { incomplete, saved } from "../../../tests/fixtures/studio"
import { newCase } from "../assignment/model"
import { deleteCase, discardEmptyCases, locateIssue, reconcileReassignedCaseLinks } from "./model"

function issue(path: string) {
  return { path, code: "invalid_draft", message: "Review this field." }
}

describe("case changes in the step editor", () => {
  it("drops empty new cases and restores the original case assignment", () => {
    const [step, ...others] = saved.draft.steps
    const empty = newCase()
    const partial = { ...newCase(), situation: "Patient role in progress" }
    const draft = { ...saved.draft,
      cases: [...saved.draft.cases, { ...empty, public_situation: "   " }, newCase(), partial],
      steps: [{ ...step, case_id: empty.id }, ...others],
    }

    const cleaned = discardEmptyCases({ opened: saved, pending: draft, stepId: step.id, reassignedStepIds: [step.id] })

    expect(cleaned.pending.cases).toEqual([...saved.draft.cases, partial])
    expect(cleaned.pending.steps).toEqual(saved.draft.steps)
    expect(discardEmptyCases(cleaned)).toBe(cleaned)
    expect(reconcileReassignedCaseLinks(cleaned).steps).toEqual(saved.draft.steps)
  })

  it("leaves an unassigned step unassigned when its empty new case is discarded", () => {
    const [step] = incomplete.draft.steps
    const empty = { ...newCase(), reactions: [{ id: crypto.randomUUID(), trigger: " ", response: "" }] }
    const pending = { ...incomplete.draft, cases: [empty], steps: [{ ...step, case_id: empty.id }] }

    expect(discardEmptyCases({ opened: incomplete, pending, stepId: step.id }).pending).toEqual(incomplete.draft)
  })

  it("deletes a shared case and only clears its assignments and evidence links", () => {
    const [step, other, ...rest] = saved.draft.steps
    const source = saved.draft.cases.find(row => row.id === step.case_id)!
    const shared = { ...other, case_id: source.id, objectives: step.objectives }
    const before = { ...saved.draft, steps: [step, shared, ...rest] }

    const deleted = deleteCase(before, source.id)

    expect(deleted.cases).toEqual(before.cases.filter(row => row.id !== source.id))
    for (const row of [step, shared]) {
      expect(deleted.steps.find(item => item.id === row.id)).toEqual({
        ...row, case_id: null,
        objectives: row.objectives.map(objective => ({ ...objective, fact_ids: [], reaction_ids: [] })),
      })
    }
    expect(deleted.steps.slice(2)).toEqual(rest)
  })

  it("preserves objective statements and valid evidence links when replacing a case", () => {
    const [step, ...others] = saved.draft.steps
    const [previous, replacement] = saved.draft.cases
    const sharedFact = previous.facts[0]
    const selectedCase = { ...replacement, facts: [sharedFact] }
    const objective = {
      ...step.objectives[0],
      fact_ids: [sharedFact.id, previous.facts[1].id],
      reaction_ids: [previous.reactions[0].id, replacement.reactions[0].id],
    }
    const reassigned = { ...step, case_id: selectedCase.id, objectives: [objective] }
    const pending = { ...saved.draft, cases: [previous, selectedCase], steps: [reassigned, ...others] }

    const ready = reconcileReassignedCaseLinks({ opened: saved, pending, stepId: step.id, reassignedStepIds: [step.id] })

    expect(ready.steps[0]).toEqual({
      ...reassigned, objectives: [{ ...objective, fact_ids: [sharedFact.id], reaction_ids: [replacement.reactions[0].id] }],
    })
    expect(ready.steps.slice(1)).toEqual(others)
    expect(ready.cases).toBe(pending.cases)
    expect(reassigned.objectives[0]).toEqual(objective)
    expect(reassigned.objectives[0].fact_ids).toHaveLength(2)
    expect(reassigned.objectives[0].reaction_ids).toHaveLength(2)
  })

  it("clears evidence links on unassignment and keeps uncommitted links available until the save succeeds", () => {
    const [step, ...others] = saved.draft.steps
    const pending = { ...saved.draft, steps: [{ ...step, case_id: null }, ...others] }

    const ready = reconcileReassignedCaseLinks({ opened: saved, pending, stepId: step.id, reassignedStepIds: [step.id] })

    expect(ready.steps[0]).toEqual({
      ...step, case_id: null, objectives: step.objectives.map(objective => ({ ...objective, fact_ids: [], reaction_ids: [] })),
    })
    expect(pending.steps[0].objectives).toBe(step.objectives)
  })

  it("removes links added in a temporary case when the author returns to the original case", () => {
    const [step, ...others] = saved.draft.steps
    const replacementReaction = saved.draft.cases[1].reactions[0]
    const [objective, ...criteria] = step.objectives
    const pending = { ...saved.draft, steps: [{
      ...step, objectives: [{ ...objective, reaction_ids: [replacementReaction.id] }, ...criteria],
    }, ...others] }
    const edit = { opened: saved, pending, stepId: step.id }

    expect(reconcileReassignedCaseLinks({ ...edit, reassignedStepIds: [step.id] }).steps[0]).toEqual(step)
    expect(reconcileReassignedCaseLinks(edit)).toBe(pending)
  })
})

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
