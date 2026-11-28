import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { expect, test, vi } from "vitest"
import { characters, incomplete, saved, workspace } from "../../../tests/fixtures/studio"
import { PathBuilder, PathsCatalogue, WorkspaceShell, builderHref } from "./index"

function props() {
  return {
    saved, characters,
    selectedStepId: saved.draft.steps[0].id,
    onSelect: vi.fn(), onAdd: vi.fn(), onEdit: vi.fn(), onReorder: vi.fn().mockResolvedValue(undefined),
  }
}

test("presents authorized path links, their distinct counts, and recoverable catalogue states", async () => {
  const user = userEvent.setup()
  const retry = vi.fn()
  const view = render(<PathsCatalogue paths={null} onRetry={retry} />)
  expect(screen.getByRole("status")).toHaveTextContent("Loading")
  view.rerender(<PathsCatalogue paths={null} error="Service unavailable." onRetry={retry} />)
  await user.click(screen.getByRole("button", { name: "Retry" }))
  expect(retry).toHaveBeenCalledOnce()
  view.rerender(<PathsCatalogue paths={[]} onRetry={retry} />)
  expect(screen.getByText(/No learning paths/)).toBeVisible()
  view.rerender(<PathsCatalogue paths={workspace.paths} onRetry={retry} />)
  for (const path of workspace.paths) {
    const href = (screen.getByRole("link", { name: path.title }) as HTMLAnchorElement).href
    const target = new URL(href)
    expect(target.pathname.replace(/\/$/, "")).toEqual("/builder")
    expect(target.search).toEqual(new URL(builderHref(path.path_id), location.origin).search)
  }
})

test("uses the confirmed draft order, retries against its revision and keeps exam last", async () => {
  const user = userEvent.setup()
  const handlers = props()
  handlers.onReorder.mockRejectedValueOnce(new Error("unavailable"))
  const { rerender } = render(<PathBuilder {...handlers} />)
  expect(screen.getByRole("button", { name: "Move earlier" })).toBeDisabled()
  await user.click(screen.getByRole("button", { name: "Move later" }))
  const initialOrder = saved.draft.steps.map(step => step.id)
  const expectedOrder = [initialOrder[1], initialOrder[0], ...initialOrder.slice(2)]
  expect(handlers.onReorder).toHaveBeenCalledWith(expectedOrder, saved.draft_revision)
  expect(screen.getByRole("alert")).toHaveTextContent("Showing the saved order")
  expect(screen.getAllByRole("listitem")[0]).toHaveTextContent(saved.draft.steps[0].title)
  await user.click(screen.getByRole("button", { name: "Retry move" }))
  expect(handlers.onReorder).toHaveBeenCalledTimes(2)
  const orderedSteps = expectedOrder.map(id => saved.draft.steps.find(step => step.id === id)!)
  rerender(<PathBuilder {...handlers} saved={{...saved, draft_revision: saved.draft_revision + 1, draft:{...saved.draft, steps: orderedSteps}}} />)
  const selected = screen.getByRole("button", { pressed: true })
  expect(selected).toHaveTextContent(saved.draft.steps[0].title)
  await vi.waitFor(() => expect(selected).toHaveFocus())
  expect(screen.getByRole("button", { name: "Move later" })).toBeDisabled()
})

test("shows the selected exam criteria, retains selection after collapse and allows empty practice paths", async () => {
  const user = userEvent.setup()
  const edit = vi.fn()
  const add = vi.fn()
  const exam = incomplete.draft.steps[0]
  render(<PathBuilder {...props()} saved={incomplete} selectedStepId={exam.id} onEdit={edit} onAdd={add} />)
  expect(screen.queryByRole("button", { name: /Move earlier|Move later/ })).toBeNull()
  const details = screen.getByRole("button", { name: "Step details" })
  await user.click(details)
  expect(screen.queryByRole("button", { name: "Edit exam" })).toBeNull()
  await user.click(details)
  expect(screen.getByText("No grading criteria assigned.")).toBeVisible()
  await user.click(screen.getByRole("button", { name: "Edit exam" }))
  expect(edit).toHaveBeenCalledWith(exam)
  await user.click(screen.getByRole("button", { name: "Add practice step" }))
  expect(add).toHaveBeenCalledOnce()
})

test("collapses the sidebar independently and guards sign-out", async () => {
  const user = userEvent.setup()
  const signOut = vi.fn()
  render(<WorkspaceShell displayName="Alex Morgan" location="builder" pathTitle="Conversation skills"
    onSignOut={signOut} allowNavigation={() => false}>Test workspace</WorkspaceShell>)
  const nav = screen.getByRole("navigation", { name: "Workspace" })
  expect(within(nav).getByRole("link", { name: "Learning paths" })).toHaveAttribute("aria-current", "location")
  await user.click(screen.getByRole("button", { name: "Collapse sidebar" }))
  expect(screen.queryByRole("navigation", { name: "Workspace" })).toBeNull()
  await user.click(screen.getByRole("button", { name: "Expand sidebar" }))
  await user.click(screen.getByRole("button", { name: /Account for/ }))
  await user.click(screen.getByRole("button", { name: "Sign out" }))
  expect(signOut).not.toHaveBeenCalled()
})

test("pins an implicit first selection before moving and flags missing character revisions", async () => {
  const handlers = props()
  const changedCharacters = characters.map(character => ({ ...character, revision: character.revision + 1 }))
  render(<PathBuilder {...handlers} characters={changedCharacters} selectedStepId={null} />)
  expect(screen.getAllByText("Character revision unavailable").length).toBeGreaterThan(0)
  await userEvent.setup().click(screen.getByRole("button", { name: "Move later" }))
  expect(handlers.onSelect).toHaveBeenCalledWith(saved.draft.steps[0].id)
})
