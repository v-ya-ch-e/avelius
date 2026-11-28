import { test, expect } from "@playwright/test";
import type { Draft, Studio } from "../src/api";
test("educator connects, edits, recovers from a failed save, previews and publishes", async ({
  page,
}) => {
  const names = [
    "Daniel Brooks",
    "Leyla Demir",
    "Mara Weber",
    "Jonas Fischer",
    "Eva Park",
  ];
  const titles = [
    "Put a patient at ease",
    "Explain next steps",
    "Understand the patient’s routine",
    "Call after discharge",
    "Final patient call",
  ];
  const characters: Draft["characters"] = names.map((name, i) => ({
    id: "c" + i,
    name,
    portrait_key: name.split(" ")[0].toLowerCase(),
    voice_key: "maya",
    attitude: "Reserved",
    difficulty: "Intermediate",
  }));
  const snapshot: Studio = {
    revision: 1,
    published_revision: null,
    voices: [{ key: "maya", label: "Maya · Warm" }],
    draft: {
      title: "Conversation skills",
      characters,
      steps: titles.map((title, i) => ({
        id: "s" + i,
        kind: i === 4 ? "exam" : "practice",
        title,
        character_id: "c" + i,
        topic: "Daily routines",
        difficulty: "Intermediate",
        objectives: ["Ask about a typical morning."],
      })),
    },
  };
  let failSave = true;
  let initialRequest = true;
  await page.route("https://doubleu.team/v1/**", async (route) => {
    const req = route.request();
    expect(req.headers().authorization).toBeUndefined();
    if (initialRequest) {
      initialRequest = false;
      expect(req.url()).toBe("https://doubleu.team/v1/studio/path");
      await route.fulfill({ status: 503, body: "Service unavailable" });
      return;
    }
    if (req.method() === "PUT") {
      if (failSave) {
        failSave = false;
        await route.fulfill({
          status: 503,
          json: { error: { message: "Try again shortly." } },
        });
        return;
      }
      const data = req.postDataJSON();
      expect(data.base_revision).toBe(snapshot.revision);
      snapshot.revision++;
      snapshot.draft = data.draft;
    }
    if (req.url().endsWith("/publications")) {
      expect(req.postDataJSON().draft_revision).toBe(snapshot.revision);
      snapshot.published_revision = snapshot.revision;
      await route.fulfill({
        json: { draft_revision: snapshot.revision, version_id: "v2" },
      });
      return;
    }
    await route.fulfill({ json: snapshot });
  });
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText(
    "temporarily unavailable",
  );
  await page.getByRole("button", { name: "Try again" }).click();
  await page
    .getByRole("button", { name: /Understand the patient’s routine.*Mara/ })
    .click();
  await expect(page.locator(".chip").first()).toHaveCSS("border-radius", "8px");
  if (process.env.AVELIUS_SCREENSHOTS)
    await page.screenshot({
      path: process.env.AVELIUS_SCREENSHOTS + "/studio.png",
    });
  await page.getByRole("button", { name: "Edit step" }).click();
  await page.getByLabel("Case title").fill("Explore the morning routine");
  await page.getByRole("button", { name: "Save step" }).click();
  await expect(page.getByRole("alert")).toContainText("Try again");
  await expect(page.getByLabel("Case title")).toHaveValue(
    "Explore the morning routine",
  );
  await page.getByRole("button", { name: "Save step" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("button", { name: "Move earlier" }).click();
  await expect(page.locator(".row").nth(1)).toContainText(
    "Explore the morning routine",
  );
  await page.getByRole("button", { name: "Characters", exact: true }).click();
  await page.getByRole("button", { name: "Edit Mara Weber" }).click();
  await page.getByLabel("Character name").fill("Mara W.");
  await page.getByRole("button", { name: "Save character" }).click();
  await expect(page.getByRole("heading", { name: "Mara W." })).toBeVisible();
  await page.getByRole("button", { name: /Add character/ }).click();
  await page.getByLabel("Character name").fill("Sam Lee");
  await page.getByRole("button", { name: "Concerned", exact: true }).click();
  await page.getByRole("button", { name: "Save character" }).click();
  await expect(page.getByRole("heading", { name: "Sam Lee" })).toBeVisible();
  await page.getByRole("button", { name: "Path builder", exact: true }).click();
  await page.getByRole("button", { name: /Add practice step/ }).click();
  await page.getByLabel("Case title").fill("Arrange a follow-up");
  await page
    .getByRole("button", { name: "Daily routines", exact: true })
    .click();
  await page.getByRole("button", { name: "Sam", exact: true }).click();
  await page
    .getByLabel("Practice objectives")
    .fill("Confirm the patient's availability.");
  await page.getByRole("button", { name: "Save step" }).click();
  await expect(page.locator(".row").nth(4)).toContainText(
    "Arrange a follow-up",
  );
  await expect(page.locator(".row").last()).toContainText("Final patient call");
  await page.locator(".row").last().click();
  await page.getByRole("button", { name: "Edit step" }).click();
  await page
    .getByLabel("Exam grading criteria")
    .fill("Confirm follow-up instructions.");
  await page.getByRole("button", { name: "Save exam" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("button", { name: "Learner preview" }).click();
  await page.getByRole("button", { name: /Exam.*Final patient call/ }).click();
  await expect(page.getByRole("dialog")).toContainText(
    "Exam criteria are revealed after the call.",
  );
  await page.getByRole("button", { name: "Close dialog" }).click();
  await page.getByRole("button", { name: "Publish path" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Publish path" })
    .click();
  await expect(page.locator(".state")).toHaveText("Published");
});
