import {render,screen,within} from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import {expect,it,vi} from "vitest"
import type {StudioApi} from "@/lib/api"
import {saved,preview} from "../../../tests/fixtures/studio"
import {LearnerProjection,PublishDialog} from "./index"

it("changes the public brief from practice to a neutral exam without any call control",async()=>{
  render(<LearnerProjection projection={preview} stepId={preview.steps[0].step_id}/>)
  expect(screen.getByText("Your objectives")).toBeVisible()
  await userEvent.click(screen.getByRole("button",{name:/Final patient call/}))
  expect(screen.queryByText("Your objectives")).not.toBeInTheDocument()
  expect(screen.getByText("Begin a conversation with the assigned patient.")).toBeVisible()
  expect(screen.getByRole("button",{name:"Start conversation"})).toBeDisabled()
})
it("requires a new review if the saved revision changed during confirmation",async()=>{
  const api={draft:vi.fn().mockResolvedValue({...saved,draft_revision:2}),publish:vi.fn()}
  const repair=vi.fn()
  render(<PublishDialog api={api as unknown as StudioApi} opened={saved} onCancel={vi.fn()} onPublished={vi.fn()} onRepair={repair}/>)
  await userEvent.click(within(screen.getByRole("alertdialog")).getByRole("button",{name:"Publish path"}))
  await userEvent.click(await screen.findByText("Review current draft"))
  expect(api.publish).not.toHaveBeenCalled()
  expect(repair).toHaveBeenCalled()
})
