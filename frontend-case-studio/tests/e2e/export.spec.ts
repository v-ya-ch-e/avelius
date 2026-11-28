import { test, expect } from "@playwright/test"
import { availablePathId, studioFixture, signIn } from "./fixture"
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
  await expect(edit).toBeVisible()
  await expect(page.getByLabel("Educator credential")).toHaveCount(0)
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

test("a failed write retains input and recovers from offline, retry limits, field errors and temporary service loss", async ({
  page,
}) => {
  const f = studioFixture()
  await f.install(page)
  await page.goto("/")
  await signIn(page)
  await page.getByRole("button", { name: "Edit step", exact: true }).click()
  const title = page.getByLabel("Case title")
  await title.fill("Recoverable draft")
  let status = 0
  const draft = /\/v2\/studio\/paths\/[^/]+\/draft$/
  await page.route(draft, async (route) => {
    if (route.request().method() !== "PUT" || status === 200) return route.fallback()
    if (status === 0) return route.abort("internetdisconnected")
    return route.fulfill({
      status,
      headers: { "Retry-After": "1" },
      json: {
        error: {
          code: "fixture_failure",
          fields:
            status === 422
              ? [{ path: "/draft/steps/0/title", code: "invalid", message: "Check this title." }]
              : [],
        },
      },
    })
  })
  const save = page.getByRole("button", { name: "Save step" })
  await save.click()
  await expect(page.getByText(/connection was interrupted/i)).toBeVisible()
  for (const [failure, message] of [
    [503, /service is unavailable/i],
    [422, /check the indicated fields/i],
    [429, /service is busy/i],
  ] as const) {
    status = failure
    await save.click()
    await expect(page.getByText(message)).toBeVisible()
    await expect(title).toHaveValue("Recoverable draft")
    if (failure === 422) {
      await page.getByRole("button", { name: /Check this title/ }).click()
      await expect(title).toBeFocused()
    }
  }
  status = 200
  await expect(async () => {
    await save.click({ timeout: 2000 })
    await expect(page.getByText("Lesson saved.")).toBeVisible({ timeout: 700 })
  }).toPass({ timeout: 6500 })
  expect(f.paths.get(saved.path_id)?.draft_revision).toBe(saved.draft_revision + 1)
})

test("an old tab can finish an open edit before reloading missing build assets", async ({ page }) => {
  const f = studioFixture()
  await f.install(page)
  await page.goto("/")
  await signIn(page)
  await page.getByRole("button", { name: "Edit step", exact: true }).click()
  await page.getByLabel("Case title").fill("Prepared in an older tab")
  await page.evaluate(() => {
    const old = document.createElement("script")
    old.src = "/_next/static/chunks/no-longer-served.js"
    document.head.appendChild(old)
  })
  const reload = page.locator("button").filter({ hasText: "Reload Studio" })
  await expect(reload).toBeDisabled()
  await expect(page.getByLabel("Case title")).toHaveValue("Prepared in an older tab")
  await page.getByRole("button", { name: "Save step" }).click()
  await expect(reload).toBeEnabled()
  await reload.click()
  await expect(page.getByRole("button", {name: "Edit step", exact: true})).toBeVisible()
  expect(f.paths.get(saved.path_id)?.draft.steps[0].title).toBe("Prepared in an older tab")
})

test("a revoked draft is removed from the screen during a pending save", async ({ page }) => {
  const f = studioFixture()
  await f.install(page)
  await page.goto("/")
  await signIn(page)
  await page.getByRole("button", { name: "Edit step", exact: true }).click()
  await page.getByLabel("Case title").fill("No longer authorized")
  await page.route(/\/paths\/[^/]+\/draft$/, (route) =>
    route.fulfill({ status: 404, json: { error: { code: "not_found", fields: [] } } }),
  )
  await page.getByRole("button", { name: "Save step" }).click()
  await expect(page.getByRole("link", { name: "Return to learning paths" })).toBeVisible()
  await expect(page.getByLabel("Case title")).toHaveCount(0)
  await expect(page.getByRole("heading", { name: saved.draft.title })).toHaveCount(0)
})
test("empty discovery and unavailable discovery produce distinct workspace states", async ({ page }) => {
  let available = false
  await page.route("**/v2/studio/paths", (route) =>
    available
      ? route.fulfill({
          json: { educator_id: "empty", display_name: "Alex Morgan", current_path_id: null, paths: [] },
        })
      : route.fulfill({ status: 503, json: { error: { code: "unavailable", fields: [] } } }),
  )
  await page.goto("/")
  await signIn(page)
  await expect(page.getByText("The service is unavailable. Try again shortly.")).toBeVisible()
  available = true
  await signIn(page)
  await expect(page.getByText("No learning paths are assigned to this workspace.")).toBeVisible()
})

test("creates an authorized path from the shared Add menu and reopens it after reload", async ({ page }) => {
  const fixture = studioFixture()
  await fixture.install(page)
  await page.goto("/")
  await signIn(page)
  await page.getByRole("button", { name: "Add", exact: true }).click()
  await page.getByRole("menuitem", { name: "Learning path" }).click()
  await page.getByLabel("Path title").fill("Cardiology conversations")
  await page.getByRole("button", { name: "Create draft" }).click()
  await expect(page).toHaveURL(new RegExp(availablePathId))
  await expect(page.getByRole("heading", { name: "Cardiology conversations" })).toBeVisible()
  await page.reload()
  await expect(page.getByRole("button", { name: "Edit exam", exact: true })).toBeVisible()
  await page.getByRole("button", { name: "Learner preview" }).click()
  await expect(page.getByText("Add at least one practice step.")).toBeVisible()
  await page.getByRole("button", { name: "Repair assignment" }).click()
  await expect(page.getByRole("dialog", { name: "Add practice step" })).toBeVisible()
})

test("shows the demo learner preview without scrolling on desktop or in either mobile view", async ({ page }) => {
  const fixture = studioFixture()
  await fixture.install(page)
  await page.setViewportSize({width: 1024, height: 680})
  await page.goto("/")
  await signIn(page)
  await page.getByRole("button", {name: "Learner preview"}).click()
  const dialog = page.getByRole("dialog", {name: "Learner preview"})
  const fits = () => dialog.evaluate((element) =>
    [element, ...element.querySelectorAll<HTMLElement>("*")]
      .filter(node => /auto|scroll/.test(getComputedStyle(node).overflowY))
      .every(node => node.scrollHeight <= node.clientHeight + 1))
  await expect(dialog.getByRole("heading", {name: "Case brief"})).toBeVisible()
  await expect.poll(fits).toBe(true)
  await page.setViewportSize({width:390,height:645})
  await expect(dialog.getByRole("button", {name: "Learning path"})).toBeVisible()
  await expect.poll(fits).toBe(true)
  await dialog.getByRole("button", {name: "Case brief"}).click()
  await expect(dialog.getByRole("button", {name: "Start conversation"})).toBeInViewport()
  await expect.poll(fits).toBe(true)
})
