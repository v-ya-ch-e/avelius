import { describe, expect, it } from "vitest";
import { briefSchema, orderStepsByLesson } from "../../src/lib/contracts";
import { rebaseDraft } from "../../src/lib/api/rebase";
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
