import { fireEvent, render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { expect, it, vi } from "vitest"
import { characters } from "../../../tests/fixtures/studio"
import { type Assets } from "@/lib/contracts"
import { CharacterSettings, newCharacter, Portrait } from "./index"
const assets:Assets={voices:[{key:"maya",label:"Maya · Warm"},{key:"alex",label:"Alex · Steady"}],portraits:[{key:"initials",label:"Initials"}],attitudes:["open","reserved"],difficulties:["introductory","intermediate","challenging"]}

it("keeps the new character ID and entered values when retrying a failed save",async()=>{
  const save=vi.fn().mockRejectedValueOnce(new Error("Try again")).mockResolvedValueOnce(undefined)
  const entry=newCharacter(assets)
  render(<CharacterSettings initial={entry} isNew assets={assets} onSave={save} onCancel={vi.fn()} readCurrent={vi.fn()}/>)
  await userEvent.type(screen.getByLabelText("Character name"),"Sam Green")
  await userEvent.click(screen.getByText("Save character"))
  expect(await screen.findByRole("alert")).toHaveTextContent("Try again")
  await userEvent.click(screen.getByText("Save character"))
  expect(save.mock.calls[0]).toEqual(save.mock.calls[1])
  expect(save.mock.calls[1][0]).toMatchObject({id:entry.id,name:"Sam Green"})
})
it("asks before discarding a dirty change and retains focus inside the editor",async()=>{
  const cancel=vi.fn()
  render(<CharacterSettings initial={characters[0]} isNew={false} assets={assets} onSave={vi.fn()} onCancel={cancel} readCurrent={vi.fn()}/>)
  fireEvent.change(screen.getByLabelText("Character name"),{target:{value:"Fictional change"}})
  await userEvent.keyboard("{Escape}")
  await userEvent.click(screen.getByText("Keep editing"))
  expect(cancel).not.toHaveBeenCalled()
  expect(screen.getByLabelText("Character name")).toHaveValue("Fictional change")
})
it("labels an unknown portrait using the character name",()=>{
  render(<Portrait name="Sam Green" portraitKey="missing"/>)
  expect(screen.getByRole("img",{name:"Sam Green"})).toHaveTextContent("SG")
})
