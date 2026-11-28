import { expect, test, type Locator, type Page } from "@playwright/test"
import { saved } from "../fixtures/studio"
import { studioFixture } from "./fixture"

async function visibleFocus(target: Locator) {
  await expect(target).toBeFocused()
  const visibleTarget = target.locator("xpath=self::*[not(@type='radio')] | self::input[@type='radio']/ancestor::label[1]")
  await expect(visibleTarget).toBeInViewport()
  await expect.poll(() => target.evaluate(el => {
    if (!el.matches(":focus-visible")) return "keyboard focus ring missing"
    const marker = el.matches("input[type=radio]") ? el.closest("label") : el
    if (!marker) return "radio label missing"
    const style = getComputedStyle(marker)
    const hasRing = (parseFloat(style.outlineWidth) > 0 && !["none", "hidden"].includes(style.outlineStyle)) ||
      (style.boxShadow !== "none" && style.boxShadow.split(/,(?![^(]*\))/).some(shadow => {
        const lengths = shadow.replace(/(?:rgba?|oklch|color)\([^)]+\)/g, "").match(/-?[\d.]+px/g) ?? []
        return lengths.some(value => parseFloat(value) !== 0)
      }))
    return hasRing ? "visible" : [style.outline, style.boxShadow].join(" / ")
  })).toBe("visible")
}

// Traverse the native tab order. Bound the loop so a skipped control or misplaced
// focus trap produces a useful assertion against the intended control.
async function tabTo(page: Page, target: Locator, reverse = false) {
  await expect(target).toHaveCount(1)
  for (let i = 0; i < 50; i++) {
    if (await target.evaluate(el => document.activeElement === el)) break
    await page.keyboard.press(reverse ? "Shift+Tab" : "Tab")
  }
  await visibleFocus(target)
}

async function activate(page: Page, target: Locator, reverse = false) {
  await tabTo(page, target, reverse)
  await page.keyboard.press("Enter")
}

test("keyboard-only authoring, preview and publication at narrow width with larger text", async ({ page }) => {
  const fixture = studioFixture()
  await fixture.install(page)
  await page.setViewportSize({ width: 660, height: 620 })
  await page.emulateMedia({ reducedMotion: "reduce" })
  await page.goto("/paths/")
  await page.locator("html").evaluate(el => { el.style.fontSize = "125%" })
  const button = (name: string) => page.getByRole("button", { name, exact: true })
  const menu = page.getByRole("navigation", { name: "Workspace" })
  const status = page.getByRole("status")
  await tabTo(page, page.getByLabel("Educator credential"))
  await page.keyboard.type("educator")
  await activate(page, button("Open workspace"))

  await activate(page, menu.getByRole("link", { name: "Characters" }))
  const editCharacter = button("Edit Mara Weber")
  await activate(page, editCharacter)
  const settings = page.getByRole("dialog", { name: "Character settings" })
  const characterName = settings.getByLabel("Character name")
  await tabTo(page, characterName)
  await page.keyboard.press("Shift+Tab")
  await visibleFocus(settings.getByRole("button", { name: "Save character" }))
  await page.keyboard.press("Tab")
  await visibleFocus(characterName)
  await tabTo(page, settings.getByRole("radio", { name: "Maya · Warm" }))
  await page.keyboard.press("ArrowRight")
  const changedVoice = settings.getByRole("radio", { name: "Lina · Measured" })
  await expect(changedVoice).toBeChecked()
  await visibleFocus(changedVoice)
  await page.keyboard.press("Escape")
  const discard = page.getByRole("alertdialog")
  await activate(page, discard.getByRole("button", { name: "Discard changes" }))
  await expect(settings).toBeHidden()
  await visibleFocus(editCharacter)
  expect(fixture.roster[0].voice_key).toBe("maya")

  await activate(page, menu.getByRole("link", { name: "Learning paths" }), true)
  await activate(page, page.getByRole("link", { name: saved.draft.title }))
  const [first, second, exam] = saved.draft.steps
  const row = (title: string) => page.getByRole("button", { name: new RegExp(title) })
  await activate(page, row(second.title))
  await expect(row(second.title)).toHaveAttribute("aria-pressed", "true")
  const editStep = button("Edit step")
  await activate(page, editStep)
  const lesson = page.getByRole("dialog", { name: "Edit practice step" })
  const assigned = lesson.getByRole("radio", { name: "Leyla Demir" })
  await tabTo(page, assigned)
  await page.keyboard.press("ArrowLeft")
  await expect(lesson.getByRole("radio", { name: "Mara Weber" })).toBeChecked()
  await page.keyboard.press("ArrowRight")
  await expect(assigned).toBeChecked()
  await tabTo(page, lesson.getByRole("radio", { name: "Introductory", exact: true }))
  await page.keyboard.press("ArrowRight")
  const intermediate = lesson.getByRole("radio", { name: "Intermediate", exact: true })
  await expect(intermediate).toBeChecked()
  await visibleFocus(intermediate)
  await activate(page, lesson.getByRole("button", { name: "Save step" }))
  await expect(status).toHaveText("Lesson saved.")
  await visibleFocus(editStep.or(row(second.title)).and(page.locator(":focus")))
  await activate(page, button("Move earlier"))
  await expect(status).toHaveText("Step moved.")
  await visibleFocus(row(second.title))
  const persisted = fixture.paths.get(saved.path_id)!
  expect(persisted.draft.steps.map(step => step.id)).toEqual([second.id, first.id, exam.id])
  expect(persisted.draft.steps[0].difficulty_override).toBe("intermediate")

  await activate(page, row(exam.title))
  await expect(row(exam.title)).toHaveAttribute("aria-pressed", "true")
  const editExam = button("Edit exam")
  await activate(page, editExam)
  const examSheet = page.getByRole("dialog", { name: "Edit exam" })
  await tabTo(page, examSheet.getByLabel("Private criterion 1"))
  await page.keyboard.press("End")
  await page.keyboard.type(" Check understanding.")
  await activate(page, examSheet.getByRole("button", { name: "Save exam" }))
  await expect(status).toHaveText("Lesson saved.")
  await visibleFocus(editExam.or(row(exam.title)).and(page.locator(":focus")))
  expect(persisted.draft.steps.at(-1)?.objectives[0].public_focus).toContain("Check understanding.")

  const preview = button("Learner preview")
  await activate(page, preview, true)
  const projection = page.getByRole("dialog", { name: "Learner preview" })
  const brief = projection.locator('[aria-live="polite"]')
  await activate(page, projection.getByRole("button", { name: "Case brief" }))
  await expect(brief.getByRole("heading", { name: "Exam call" })).toBeVisible()
  await activate(page, projection.getByRole("button", { name: "Learning path" }))
  await activate(page, projection.getByRole("button", { name: new RegExp(first.title) }))
  await expect(brief.getByRole("heading", { name: "Before the call" })).toBeVisible()
  await expect(projection.getByRole("button", { name: "Start conversation" })).toBeDisabled()
  await activate(page, projection.getByRole("button", { name: "Done" }), true)
  await visibleFocus(preview)
  expect(fixture.requests.some(r => r.path.includes("/attempts") && r.method === "POST")).toBe(false)

  const publish = button("Publish path")
  await activate(page, publish)
  const confirmation = page.getByRole("alertdialog")
  await activate(page, confirmation.getByRole("button", { name: "Publish path" }))
  await expect(status).toHaveText(/^Published version \d+\.$/)
  await visibleFocus(publish)
  expect(fixture.history[0].draft_revision).toBe(persisted.draft_revision)
  expect(await page.locator("html").evaluate(el => el.scrollWidth <= innerWidth)).toBe(true)
})
