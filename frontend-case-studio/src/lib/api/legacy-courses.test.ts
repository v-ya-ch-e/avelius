import { describe, expect, it } from "vitest";
import wire from "../../../../backend/contracts/avelius_contracts/fixtures/v2/path.json";
import { draftReadSchema, flattenCourseDraft, previewReadSchema } from "./legacy-courses";

const flatDraft = {
  path_id: wire.publication.path_id,
  draft_revision: wire.publication.draft_revision,
  current_publication_id: wire.publication.publication_id,
  draft: wire.draft,
  checks: [],
};

describe("flat course responses", () => {
  it("uses the first step of each contiguous area as its lesson ID", () => {
    const [first, second, exam] = wire.draft.steps;
    const parsed = draftReadSchema.parse({
      ...flatDraft,
      draft: { ...wire.draft, steps: [first, second, { ...exam, clinical_area: first.clinical_area }] },
    });
    expect(parsed.draft.lessons.map(lesson => lesson.id)).toEqual([first.id, second.id, exam.id]);
    expect(parsed.draft.steps.map(step => step.lesson_id)).toEqual([first.id, second.id, exam.id]);
  });

  it("groups a flat learner projection and still rejects additional exam fields", () => {
    const parsed = previewReadSchema.parse(wire.path);
    expect(parsed.lessons.map(lesson => lesson.step_ids)).toEqual([
      [wire.path.steps[0].step_id], [wire.path.steps[1].step_id, wire.path.steps[2].step_id],
    ]);
    const steps = wire.path.steps.map(step => step.mode === "exam" ? { ...step, situation: "Private" } : step);
    expect(previewReadSchema.safeParse({ ...wire.path, steps }).success).toBe(false);
  });

  it("encodes compatible edits and rejects lesson changes the flat format cannot store", () => {
    const view = draftReadSchema.parse(flatDraft);
    expect(view).toHaveProperty("legacyStructure", true);
    const edit = { ...view.draft, title: "Updated course" };
    expect(draftReadSchema.parse({ ...flatDraft, draft: flattenCourseDraft(edit) }).draft).toEqual(edit);
    expect(() => flattenCourseDraft({ ...edit, lessons: [
      ...edit.lessons, { id: "00000000-0000-0000-0000-000000009001", title: "New lesson" },
    ] })).toThrow(/requires each lesson to have a step/);
  });
});
