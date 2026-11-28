import { test, expect } from "@playwright/test"
import { studioFixture, signIn } from "./fixture"
import { saved, secondPathId, preview } from "../fixtures/studio"

test("a private deep link authenticates before fetching and restores focus to the editor opener", async ({
  page,
}) => {
  const fixture = studioFixture()
  await fixture.install(page)
  await page.goto(`/builder/?path=${saved.path_id}&step=${saved.draft.steps[0].id}`)
  await expect(page.getByRole("heading", { name: "Educator sign in" })).toBeVisible()
  expect(fixture.requests).toEqual([])
  await signIn(page)
  const edit = page.getByRole("button", { name: "Edit step", exact: true })
  await edit.focus()
  await page.keyboard.press("Enter")
  await expect(page.getByRole("dialog", { name: "Edit practice step" })).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(edit).toBeFocused()
  await page.reload()
  await expect(page.getByLabel("Educator credential")).toBeVisible()
  await expect(page.getByText(saved.draft.title)).toHaveCount(0)
})
test("catalogue switches and reloads an exam-only path by ID", async ({ page }) => {
  const fixture = studioFixture()
  await fixture.install(page)
  await page.goto("/")
  await signIn(page)
  await page.getByRole("link", { name: "Learning paths" }).first().click()
  await page.getByRole("link", { name: "Discharge conversations" }).click()
  await expect(page).toHaveURL(new RegExp(secondPathId))
  await page.reload()
  await signIn(page)
  await expect(page.getByRole("button", { name: "Edit exam", exact: true })).toBeVisible()
  await expect(page.getByRole("button", { name: "Add practice step" })).toBeEnabled()
})
test("resumes pending lesson text only after the same educator regains access", async ({ page }) => {
  const f = studioFixture()
  await f.install(page)
  await page.goto("/")
  await signIn(page)
  await page.getByRole("button", { name: "Edit step", exact: true }).click()
  await page.getByLabel("Case title").fill("Edited before expiry")
  f.expireNext()
  await page.getByRole("button", { name: "Save step" }).click()
  await expect(page.getByLabel("Educator credential")).toBeVisible()
  await expect(page.locator('input[value="Edited before expiry"]')).toHaveCount(0)
  await signIn(page)
  await expect(page.getByLabel("Case title")).toHaveValue("Edited before expiry")
  await page.getByRole("button", { name: "Save step" }).click()
  await expect(page.getByText("Lesson saved.")).toBeVisible()
})
test("learner projections switch the brief without a call, and a lost publish response produces one publication", async ({
  page,
}) => {
  const f = studioFixture()
  await f.install(page)
  await page.goto("/")
  await signIn(page)
  await page.getByRole("button", { name: "Edit step", exact: true }).click()
  await page.getByLabel("Case title").fill("Routine practice")
  await page.getByRole("button", { name: "Save step" }).click()
  await page.getByRole("button", { name: "Learner preview" }).click()
  await page.getByRole("button", { name: new RegExp(preview.steps.at(-1)!.title) }).click()
  await expect(page.getByText("Your task")).toBeVisible()
  await expect(page.getByRole("button", { name: "Start conversation" })).toBeDisabled()
  await page.getByRole("button", { name: "Done" }).click()
  const open = page.getByRole("button", { name: "Publish path", exact: true })
  await open.click()
  await page.getByRole("button", { name: "Cancel" }).click()
  expect(f.history).toHaveLength(1)
  f.losePublish()
  await open.click()
  await page.getByRole("alertdialog").getByRole("button", { name: "Publish path" }).click()
  await expect(page.getByRole("status")).toContainText("Published version 2.")
  expect(f.history).toHaveLength(2)
  expect(f.requests.filter((r) => r.method === "POST" && r.path.includes("attempts"))).toEqual([])
})
test("an out-of-scope learner sees no private views", async ({ page }) => {
  const f = studioFixture()
  await f.install(page)
  await page.goto("/characters/")
  await signIn(page, "learner")
  await expect(page.getByRole("alert").filter({ hasText: "Educator access is required." })).toBeVisible()
  expect(await page.getByText("Mara Weber").count()).toBe(0)
})
test("two isolated educators compare a stale edit, reapply and save against the reviewed head", async ({
  browser,
  baseURL,
}) => {
  const fixture = studioFixture()
  const contexts = await Promise.all([browser.newContext({ baseURL }), browser.newContext({ baseURL })])
  try {
    const [first, second] = await Promise.all(
      contexts.map(async (c) => {
        const page = await c.newPage()
        await fixture.install(page)
        await page.goto("/")
        await signIn(page)
        await page.getByRole("button", { name: "Edit step", exact: true }).click()
        return page
      }),
    )
    await first.getByLabel("Case title").fill("First saved wording")
    await second.getByLabel("Case title").fill("Second proposed wording")
    await first.getByRole("button", { name: "Save step" }).click()
    await expect(first.getByText("Lesson saved.")).toBeVisible()
    await second.getByRole("button", { name: "Save step" }).click()
    await expect(second.getByText(/Saved · First saved wording/)).toBeVisible()
    await second.getByRole("button", { name: "Reapply my edits" }).click()
    await expect(second.getByLabel("Case title")).toHaveValue("Second proposed wording")
    await second.getByRole("button", { name: "Save step" }).click()
    await expect(second.getByText("Lesson saved.")).toBeVisible()
    expect(fixture.paths.get(saved.path_id)?.draft_revision).toBe(saved.draft_revision + 2)
  } finally {
    await Promise.all(contexts.map((c) => c.close()))
  }
})
