import {useState} from "react"
import {render,screen,within} from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import {expect,it} from "vitest"
import {saved,characters} from "../../../tests/fixtures/studio"
import {AssignmentEditor} from "./index"

it("preserves the teaching task and lets the author repair missing references in the pending form",async()=>{
  function Form() {
    const [step,setStep]=useState(saved.draft.steps[1])
    const [cases,setCases]=useState(saved.draft.cases)
    return <AssignmentEditor step={step} cases={cases} characters={characters} onChange={(s,c)=>{setStep(s);setCases(c)}}/>
  }
  render(<Form/>)
  await userEvent.click(screen.getByText("Case content and assessment"))
  const task=screen.getByLabelText("Learner task")
  const original=(task as HTMLTextAreaElement).value
  await userEvent.click(screen.getByText("Remove reaction 2"))
  const errors=screen.getAllByRole("alert")
  await userEvent.click(within(errors[0]).getByText("Remove broken references"))
  expect(task).toHaveValue(original)
  await userEvent.type(screen.getByLabelText("Required patient identity (optional)"),"Another person")
  expect(screen.getByText(/This case requires Another person/)).toBeVisible()
})
