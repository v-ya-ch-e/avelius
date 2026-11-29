import { describe, expect, it } from "vitest";
import { briefSchema, orderStepsByLesson } from "../../src/lib/contracts";
import { rebaseDraft } from "../../src/lib/api/rebase";
import { deleteCase } from "../../src/features/steps/model";
import { completed, corrected, correctedTranscript, emptyWorkspace, examBrief, incomplete, saved, transcript, workspace } from "./studio";

describe("Studio wire contract", () => {
  it("keeps two authorized paths and a saved incomplete exam distinct from no assigned paths", () => {
    expect(workspace.paths.map(p => p.path_id)).toEqual([saved.path_id, incomplete.path_id]);
    expect(incomplete.draft.steps.map(s => s.mode)).toEqual(["exam"]);
    expect(emptyWorkspace.paths).toEqual([]);
  });
  it("accepts a public exam brief and rejects rubric or patient-only material", () => {
    expect(JSON.stringify(examBrief)).not.toMatch(/ACTOR_PRIVATE|ASSESSOR_PRIVATE/);
    for (const key of ["objectives", "criteria", "situation", "expected_actions"]) {
      expect(briefSchema.safeParse({ ...examBrief, [key]: [] }).success).toBe(false);
    }
  });
  it("retains a destination lesson if another editor removed it before a step was moved", () => {
    const empty = { id: crypto.randomUUID(), title: "After discharge" };
    const revision = {...saved, draft: {...saved.draft, lessons: [...saved.draft.lessons, empty]}};
    const [step, ...others] = revision.draft.steps;
    const pending = orderStepsByLesson({...revision.draft, steps: [...others, {...step, lesson_id: empty.id}]});
    const merged = rebaseDraft(revision, pending, saved);
    expect(merged.conflicts).toContain("/draft/lessons/" + empty.id);
    expect(merged.draft.lessons.at(-1)).toEqual(empty);
    expect(merged.draft.steps.at(-1)?.lesson_id).toBe(empty.id);
  });
  it("retains a deleted case if the latest revision assigned it to an additional step", () => {
    const [step, other, ...rest] = saved.draft.steps;
    const source = saved.draft.cases.find(row => row.id === step.case_id)!;
    const newlyLinked = { ...other, case_id: source.id, objectives: [] };
    const latest = { ...saved, draft_revision: saved.draft_revision + 1,
      draft: { ...saved.draft, steps: [step, newlyLinked, ...rest] } };

    const merged = rebaseDraft(saved, deleteCase(saved.draft, source.id), latest);

    expect(merged.draft.cases).toContainEqual(source);
    expect(merged.draft.steps).toContainEqual(newlyLinked);
    expect(merged.conflicts).toContain(`/draft/steps/${other.id}/case_id`);
  });
  it("keeps remotely added objectives and removes references to a case deleted during the edit", () => {
    const [step, ...rest] = saved.draft.steps;
    const source = saved.draft.cases.find(row => row.id === step.case_id)!;
    const added = { ...step.objectives[0], id: crypto.randomUUID(), fact_ids: [source.facts[0].id] };
    const latest = { ...saved, draft_revision: saved.draft_revision + 1,
      draft: { ...saved.draft, steps: [{ ...step, objectives: [...step.objectives, added] }, ...rest] } };

    const merged = rebaseDraft(saved, deleteCase(saved.draft, source.id), latest);

    expect(merged.draft.cases).not.toContainEqual(source);
    expect(merged.draft.steps[0].objectives).toContainEqual({ ...added, fact_ids: [], reaction_ids: [] });
    expect(merged.conflicts).toContain(`/draft/steps/${step.id}/objectives/${added.id}`);
  });
  it("preserves the attempt and stable turn on a correction and invalidates the old review", () => {
    expect(completed.attempt.id).toBe(corrected.attempt.id);
    expect(completed.review?.transcript_revision).toBe(transcript.revision);
    expect(corrected.attempt.transcript_revision).toBe(correctedTranscript.revision);
    expect(correctedTranscript.turns[0].id).toBe(transcript.turns[0].id);
    expect(corrected.review).toBeNull();
    expect(completed.passed).toBe(true);
    expect(corrected.passed).toBeNull();
  });
});
