import { expect, test } from "@playwright/test"

test("deep link loads and restores keyboard focus after navigation is dismissed", async ({ page }) => {
  const response = await page.goto("/builder/?path=fixture-new&step=fixture-selected")
  expect(response?.status()).toBe(200)
  await expect(page.getByRole("heading", { name: "Path builder" })).toBeVisible()
  const trigger = page.getByRole("button", { name: "Workspace navigation" })
  await trigger.focus()
  await page.keyboard.press("Enter")
  await expect(page.getByRole("dialog", { name: "Case Studio" })).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(trigger).toBeFocused()
})
