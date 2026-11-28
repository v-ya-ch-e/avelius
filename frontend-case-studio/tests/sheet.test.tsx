import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { expect, test } from "vitest"
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "@/components/ui/sheet"

test("sheet opens, announces its title and description, and restores keyboard focus", async () => {
  const user = userEvent.setup()
  render(
    <Sheet>
      <SheetTrigger>Edit lesson</SheetTrigger>
      <SheetContent>
        <SheetTitle>Lesson details</SheetTitle>
        <SheetDescription>Review the selected lesson.</SheetDescription>
      </SheetContent>
    </Sheet>,
  )
  await user.tab()
  await user.keyboard("{Enter}")
  expect(screen.getByRole("dialog", { name: "Lesson details" })).toHaveAccessibleDescription("Review the selected lesson.")
  await user.keyboard("{Escape}")
  expect(screen.getByRole("button", { name: "Edit lesson" })).toHaveFocus()
})
