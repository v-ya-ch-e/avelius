import { describe, expect, it } from "vitest";
import { publicPathSchema } from "../../src/lib/contracts";
import { completed, corrected, correctedTranscript, emptyWorkspace, incomplete, preview, saved, transcript, workspace } from "./studio";

describe("Studio wire contract", () => {
  it("keeps two authorized paths and a saved incomplete exam distinct from no assigned paths", () => {
    expect(workspace.paths.map(p => p.path_id)).toEqual([saved.path_id, incomplete.path_id]);
    expect(incomplete.draft.steps.map(s => s.mode)).toEqual(["exam"]);
    expect(emptyWorkspace.paths).toEqual([]);
  });
  it("accepts public examples and rejects rubric or patient-only material at any projection boundary", () => {
    expect(JSON.stringify(preview)).not.toMatch(/ACTOR_PRIVATE|ASSESSOR_PRIVATE/);
    for (const key of ["objectives", "criteria", "situation", "expected_actions"]) {
      const p = structuredClone(preview);
      Object.assign(p.steps.at(-1)!, { [key]: [] });
      expect(publicPathSchema.safeParse(p).success).toBe(false);
    }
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
