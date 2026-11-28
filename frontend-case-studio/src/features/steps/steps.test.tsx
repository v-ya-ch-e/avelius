import { fireEvent, render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { expect, test, vi } from "vitest"
import { characters, saved } from "../../../tests/fixtures/studio"
import { StudioError } from "@/lib/api"
import type { Assets, DraftView, PathDraft } from "@/lib/contracts"
import { StepEditor, type PendingStepEdit } from "./index"

const assets:Assets={portraits:[],voices:[],attitudes:[],difficulties:["introductory","intermediate","challenging"]}
const practice=saved.draft.steps[0]
function props() {
  return {
    api:{saveDraft:vi.fn(async (opened:DraftView,pending:PathDraft)=>({...opened,draft:pending,draft_revision:opened.draft_revision+1})),
      characters:vi.fn().mockResolvedValue(characters),draft:vi.fn().mockResolvedValue(saved),assignment:vi.fn()},
    characters,assets,opened:saved,stepId:practice.id,onSaved:vi.fn(),onCancel:vi.fn(),onPending:vi.fn(),
  }
}
function changeTitle(title:string) { fireEvent.change(screen.getByRole("textbox",{name:"Case title"}),{target:{value:title}}) }

test("new practice retains one ID across reauthentication, inserts before the exam and accepts a same-value override",async()=>{
  const p=props()
  const user=userEvent.setup()
  const view=render(<StepEditor {...p} stepId={null}/>)
  changeTitle("Follow the discharge plan")
  await user.click(screen.getByRole("radio",{name:"Next steps"}))
  expect(screen.getByLabelText("Case title")).toHaveValue("Follow the discharge plan")
  await user.click(screen.getByRole("button",{name:"Keep my title"}))
  const patient=characters[1]
  await user.click(screen.getByRole("radio",{name:new RegExp(patient.name)}))
  await user.click(screen.getByRole("button",{name:/Keep .* for this step/}))
  const snapshot:PendingStepEdit=p.onPending.mock.lastCall![0]
  view.unmount()
  render(<StepEditor {...p} stepId={null} restored={snapshot}/>)
  await user.click(screen.getByRole("button",{name:"Save step"}))
  const [opened,draft]=p.api.saveDraft.mock.calls[0]
  expect(opened).toEqual(saved)
  expect(draft.steps.map(s=>s.id)).toEqual([...saved.draft.steps.slice(0,-1).map(s=>s.id),snapshot.stepId,saved.draft.steps.at(-1)!.id])
  expect(draft.steps.at(-2)).toMatchObject({id:snapshot.stepId,title:"Follow the discharge plan",character_id:patient.id,difficulty_override:patient.default_difficulty})
  expect(draft.cases).toEqual(saved.draft.cases)
  expect(p.onSaved).toHaveBeenCalledWith(expect.objectContaining({draft}),snapshot.stepId)
})

test("reassignment resets inherited difficulty and preserves case, rubric and other rows",async()=>{
  const p=props()
  render(<StepEditor {...p}/>)
  const user=userEvent.setup()
  await user.click(screen.getByRole("radio",{name:"Challenging"}))
  const patient=characters.find(c=>c.id!==practice.character_id)!
  await user.click(screen.getByRole("radio",{name:new RegExp(patient.name)}))
  changeTitle("Teaching through listening")
  await user.click(screen.getByRole("button",{name:"Save step"}))
  const draft=p.api.saveDraft.mock.calls[0][1]
  expect(draft.steps[0]).toEqual({...practice,title:"Teaching through listening",character_id:patient.id,
    character_revision:patient.revision,difficulty_override:null})
  expect(draft.steps.slice(1)).toEqual(saved.draft.steps.slice(1))
})

test("keeps private exam criteria and references until proposed wording is explicitly accepted",async()=>{
  const p=props(),user=userEvent.setup(), exam=saved.draft.steps.at(-1)!
  render(<StepEditor {...p} stepId={exam.id}/>)
  expect(screen.getByText("Learners see the criteria only after completing the call.")).toBeVisible()
  await user.click(screen.getByRole("button",{name:"Acknowledge concern"}))
  expect(p.onPending).not.toHaveBeenCalled()
  await user.selectOptions(screen.getByLabelText("Apply suggestion"),exam.objectives[0].id)
  await user.click(screen.getByRole("button",{name:"Replace selected wording"}))
  await user.click(screen.getByRole("button",{name:"Save exam"}))
  const row=p.api.saveDraft.mock.calls[0][1].steps.at(-1)!
  expect(row.objectives).toHaveLength(exam.objectives.length)
  expect(row.objectives[0]).toMatchObject({id:exam.objectives[0].id, fact_ids:exam.objectives[0].fact_ids,
    public_focus:"Acknowledge the concern the patient expresses."})
  expect(row.objectives.slice(1)).toEqual(exam.objectives.slice(1))
})

test("cancelling a changed add step requires a deliberate discard and performs zero writes",async()=>{
  const p=props(),user=userEvent.setup()
  render(<StepEditor {...p} stepId={null}/>)
  changeTitle("Uncommitted")
  await user.keyboard("{Escape}")
  await user.click(within(screen.getByRole("alertdialog")).getByRole("button",{name:"Keep editing"}))
  expect(screen.getByLabelText("Case title")).toHaveValue("Uncommitted")
  await user.click(screen.getByRole("button",{name:"Cancel"}))
  await user.click(within(screen.getByRole("alertdialog")).getByRole("button",{name:"Discard changes"}))
  expect(p.onCancel).toHaveBeenCalledOnce()
  expect(p.onPending).toHaveBeenLastCalledWith(null)
  expect(p.api.saveDraft).not.toHaveBeenCalled()
})

test("offers a reviewed reapply of concurrent title edits before saving to the new head",async()=>{
  const p=props(),user=userEvent.setup()
  const newer={...saved,draft_revision:saved.draft_revision+1,
    draft:{...saved.draft,description:"New description",steps:saved.draft.steps.map(s=>s.id===practice.id?{...s,title:"Remote title"}:s)}}
  p.api.saveDraft.mockRejectedValueOnce(new StudioError(409))
  p.api.draft.mockResolvedValue(newer)
  render(<StepEditor {...p}/>)
  changeTitle("Retained title")
  await user.click(screen.getByRole("button",{name:"Save step"}))
  expect(await screen.findByText("Saved · Remote title")).toBeVisible()
  await user.click(screen.getByRole("button",{name:"Reapply my edits"}))
  expect(p.api.saveDraft).toHaveBeenCalledTimes(1)
  await user.click(screen.getByRole("button",{name:"Save step"}))
  expect(p.api.saveDraft.mock.calls[1][0]).toEqual(newer)
  expect(p.api.saveDraft.mock.calls[1][1].description).toBe("New description")
  expect(p.api.saveDraft.mock.calls[1][1].steps[0].title).toBe("Retained title")
})

test("requires acknowledgement before updating every affected character reference",async()=>{
  const p=props(),user=userEvent.setup()
  const revised=p.characters.map(c=>({...c,revision:c.revision+1,default_difficulty:"challenging" as const}))
  render(<StepEditor {...p} characters={revised}/>)
  await user.click(screen.getByRole("button",{name:"Save step"}))
  expect(screen.getByRole("heading",{name:"Updated character assignments"})).toBeVisible()
  expect(p.api.saveDraft).not.toHaveBeenCalled()
  await user.click(screen.getByRole("button",{name:"Accept character updates"}))
  await user.click(screen.getByRole("button",{name:"Save step"}))
  expect(p.api.saveDraft.mock.calls[0][1].steps.map(s=>s.character_revision)).toEqual(saved.draft.steps.map(s=>s.character_revision!+1))
  expect(p.api.saveDraft.mock.calls[0][1].steps.map(s=>s.difficulty_override)).toEqual(saved.draft.steps.map(s=>s.difficulty_override))
})

test("links a validation issue directly to its affected objective control",async()=>{
  const p=props(),user=userEvent.setup()
  p.api.saveDraft.mockRejectedValueOnce(new StudioError(422,"incomplete",[
    {path:"/draft/steps/0/objectives/0/opportunity",code:"missing",message:"Describe the opportunity."}]))
  render(<StepEditor {...p}/>)
  await user.click(screen.getByRole("button",{name:"Save step"}))
  await user.click(await screen.findByRole("button",{name:/Describe the opportunity/}))
  await vi.waitFor(()=>expect(screen.getAllByRole("textbox",{name:"Opportunity to demonstrate"})[0]).toHaveFocus())
})

test("replaces the final exam atomically after confirming what happens to the old criteria", async () => {
  const p=props(), user=userEvent.setup(), exam=saved.draft.steps.at(-1)!
  render(<StepEditor {...p} />)
  await user.click(screen.getByRole("radio", {name: "Exam"}))
  await user.click(screen.getByRole("button", {name: "Cancel change"}))
  expect(screen.getByRole("radio", {name: "Practice"})).toBeChecked()
  expect(p.onPending).not.toHaveBeenCalled()
  await user.click(screen.getByRole("radio", {name: "Exam"}))
  expect(screen.getByText(/will become practice, and its private criteria/)).toBeVisible()
  await user.click(screen.getByRole("button", {name: "Replace final exam"}))
  await user.click(screen.getByRole("button", {name: "Save exam"}))
  const steps=p.api.saveDraft.mock.calls[0][1].steps
  expect(steps.filter(step=>step.mode==="exam").map(step=>step.id)).toEqual([practice.id])
  expect(steps.at(-1)).toMatchObject({id:practice.id, mode:"exam", objectives:practice.objectives})
  expect(steps.find(step=>step.id===exam.id)).toMatchObject({mode:"practice", objectives:[],
    task:"Begin a conversation with the assigned patient."})
})
