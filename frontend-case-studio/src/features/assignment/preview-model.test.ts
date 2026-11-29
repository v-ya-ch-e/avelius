import { expect, it } from "vitest"
import { characters, saved } from "../../../tests/fixtures/studio"
import { learnerBriefForPreview } from "./preview-model"

const [practice] = saved.draft.steps
const [character] = characters
const source = saved.draft.cases.find(item => item.id === practice.case_id)!

it("projects the pending practice brief and portrait from current editor values", () => {
  const edited = {
    ...practice, title: "  Start with the patient’s story  ", task: "Invite the story.", estimated_minutes: 6,
    objectives: [{ ...practice.objectives[0], public_focus: "  Ask an open question  " },
      { ...practice.objectives[1], public_focus: "  " }],
  }
  expect(learnerBriefForPreview(edited, { ...source, public_situation: "Primary care call." }, character)).toEqual({
    isExam: false, estimatedMinutes: 6, title: "Start with the patient’s story",
    patient: character.name, portraitKey: character.portrait_key,
    brief: "Primary care call.\n\nInvite the story.", objectives: ["Ask an open question"],
  })
})

it("uses the neutral iPhone brief even if the pending exam contains a name, portrait and criteria", () => {
  expect(learnerBriefForPreview({ ...practice, mode: "exam" }, source, character)).toEqual({
    isExam: true, estimatedMinutes: practice.estimated_minutes,
    title: "Final patient call", patient: "Unknown patient", portraitKey: undefined,
    brief: "Introduce yourself and let the patient tell you what brought them here.", objectives: [],
  })
})

it("previews an incomplete new assignment before any case or character is selected", () => {
  expect(learnerBriefForPreview({ ...practice, title: "", task: "Ask what happened.", estimated_minutes: 0, objectives: [] }))
    .toEqual({
      isExam: false, estimatedMinutes: null, title: "Untitled practice step",
      patient: "Patient not assigned", portraitKey: undefined, brief: "Ask what happened.", objectives: [],
    })
})
