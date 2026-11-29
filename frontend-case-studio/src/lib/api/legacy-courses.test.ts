import { describe, expect, it } from "vitest";
import wire from "../../../../backend/contracts/avelius_contracts/fixtures/v2/path.json";
import { draftReadSchema, flattenCourseDraft } from "./legacy-courses";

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

  it("encodes compatible edits and rejects lesson changes the flat format cannot store", () => {
    const view = draftReadSchema.parse(flatDraft);
    expect(view).toHaveProperty("legacyStructure", true);
    const edit = { ...view.draft, title: "Updated course" };
    expect(draftReadSchema.parse({ ...flatDraft, draft: flattenCourseDraft(edit) }).draft).toEqual(edit);
    expect(() => flattenCourseDraft({ ...edit, lessons: [
      ...edit.lessons, { id: "00000000-0000-0000-0000-000000009001", title: "New lesson" },
    ] })).toThrow(/requires each lesson to have a step/);
  });

  it("retains descriptions in structured drafts and rejects lossy writes to a flat server", () => {
    const view = draftReadSchema.parse(flatDraft);
    const [first, ...rest] = view.draft.lessons;
    const description = "Review open questions before practising how to explore routines.";
    const draft = { ...view.draft, lessons: [{ ...first, description: ` ${description} ` }, ...rest] };
    expect(draftReadSchema.parse({ ...flatDraft, draft }).draft.lessons[0].description).toBe(description);
    expect(() => flattenCourseDraft(draft)).toThrow(/Saving lesson descriptions requires an updated server/);
  });
});
