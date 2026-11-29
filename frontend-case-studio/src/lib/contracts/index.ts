// Keep the educator draft and the public projection separate at the parsing boundary.
import { z } from "zod";

const id = z.guid();
const revision = z.int().positive();
const count = z.int().nonnegative();
const label = z.string().trim().min(1).max(160);
const line = z.string().trim().min(1).max(2000);
export const difficultySchema = z.enum(["introductory", "intermediate", "challenging"]);
export const attitudeSchema = z.enum(["open", "curious", "reserved", "concerned", "distracted"]);
export const voiceSchema = z.enum(["maya", "lina", "alex"]);
export const characterSchema = z.object({
  id, revision, name: label, portrait_key: label, voice_key: voiceSchema,
  attitude: attitudeSchema, default_difficulty: difficultySchema, delivery: line,
});
export const factSchema = z.object({
  id, knowledge: z.enum(["known", "uncertain", "not_known"]), patient_wording: line,
  clinician_truth: line, disclosure: z.enum(["opening", "when_asked", "sensitive"]),
  approaches: z.array(line).max(12), boundaries: z.array(line).max(12),
});
export const reactionSchema = z.object({id, trigger: line, response: line});
export const caseSchema = z.object({
  id, revision, public_situation: line, opening: line, situation: line,
  facts: z.array(factSchema).max(48), reactions: z.array(reactionSchema).max(24),
  missing_detail_reply: line, required_patient_name: label.nullable().default(null),
});
export const objectiveSchema = z.object({
  id, public_focus: label, demonstrated: line, partly_demonstrated: line, opportunity: line,
  fact_ids: z.array(id).max(48), reaction_ids: z.array(id).max(24),
});
export const stepSchema = z.object({
  id, lesson_id: id, mode: z.enum(["practice", "exam"]), title: label, topic: label, review_model: z.string().max(140).nullish(), task: line,
  estimated_minutes: z.int().min(1).max(120), case_id: id.nullable(),
  character_id: id.nullable(), character_revision: revision.nullable(),
  difficulty_override: difficultySchema.nullable(), objectives: z.array(objectiveSchema).max(16),
});
export const lessonDescriptionLimit = 400;
const lessonSchema = z.object({
  id, title: label,
  description: z.string().trim().refine(text => [...text].length <= lessonDescriptionLimit).optional(),
});
export const pathDraftSchema = z.object({
  schema_version: z.literal(2), title: label, description: z.string().max(1000).default(""),
  cases: z.array(caseSchema).max(24), lessons: z.array(lessonSchema).max(32), steps: z.array(stepSchema).max(32),
});
export const fieldIssueSchema = z.object({path: z.string(), code: z.string(), message: z.string()});
export const draftViewSchema = z.object({
  path_id: id, draft_revision: revision, draft: pathDraftSchema, current_publication_id: id.nullable(), checks: z.array(fieldIssueSchema),
});
export const publicationSchema = z.object({
  path_id: id, publication_id: id, version_number: revision, draft_revision: revision,
  published_at: z.iso.datetime({ offset: true }),
});
const briefIdentity = {
  path_id: id, step_id: id, publication_id: id.nullable(), title: label, patient_name: label,
  portrait_key: label, estimated_minutes: revision, topic: label.nullish(), clinical_area: label.nullish(),
};
export const briefSchema = z.discriminatedUnion("mode", [
  z.strictObject({...briefIdentity, mode: z.literal("practice"), situation: line, task: line, objectives: z.array(label).max(16)}),
  z.strictObject({...briefIdentity, mode: z.literal("exam"), task: z.literal("Begin a conversation with the assigned patient.")}),
]);
export const attemptSchema = z.object({
  id, path_id: id, step_id: id, publication_id: id.nullable(), draft_revision: revision,
  parent_attempt_id: id.nullable(), mode: z.enum(["practice", "exam", "preview", "replay"]),
  patient_name: label, created_at: z.iso.datetime({offset:true}), started_at: z.string().nullable(),
  ended_at: z.string().nullable(), duration_ms: count, phase: z.enum(["joining", "active", "ended"]),
  outcome: z.enum(["ended_by_student", "objectives_completed", "interrupted", "failed_to_start"]).nullable(),
  closure: z.enum(["not_opened", "open", "closing", "confirmed", "unconfirmed"]),
  transcript_status: z.enum(["pending", "complete", "partial", "unavailable"]), transcript_revision: count,
  review_status: z.enum(["not_started", "preparing", "available", "failed", "unavailable"]),
  review_reason: label.nullable(),
});
export const turnSchema = z.object({
  id, speaker: z.enum(["student", "patient"]), start_ms: count, end_ms: count.nullable(),
  text: z.string(), finality: z.enum(["provisional", "final"]), interrupted: z.boolean(),
  delivery: z.enum(["captured", "played", "partial", "unverified"]), verified_prefix_chars: count,
});
export const transcriptSchema = z.object({attempt_id: id, revision: count, turns: z.array(turnSchema)});
const citation = z.object({turn_id: id, quote: line});
const result = z.object({
  objective_id: id, label: line, status: z.enum(["demonstrated", "partly_demonstrated", "not_observed", "cannot_assess"]),
  explanation: line, evidence: z.array(citation), limitation: line.nullable(),
});
export const reviewSchema = z.object({
  transcript_revision: count, summary: line, summary_evidence: z.array(citation), objectives: z.array(result),
  moments: z.array(z.object({id, at_ms: count, type: z.string(), title: line, explanation: line,
    turn_ids: z.array(id), excerpt: citation, objective_id: id.nullable()})).max(5),
  criteria: z.array(objectiveSchema), score_percent: count.max(100).nullable(), rating: label.nullable(),
  demonstrated_count: count, assessable_count: count, next_step: line.nullable(),
});
export const attemptDetailSchema = z.object({
  attempt: attemptSchema, review: reviewSchema.nullable(), passed: z.boolean().nullish(),
  recap: z.object({transcript_revision: count, summary: line}).nullish(),
});
export const detailSchema = attemptDetailSchema.extend({
  pin: z.object({path_id: id, step_id: id, publication_id: id, draft_revision:revision,
    case_id:id, case_revision:revision, character_id:id, character_revision:revision,
    provider_config_version:label, reviewer_policy_version:label}),
});
export const assignmentSchema = z.object({
  draft_revision: revision, brief: briefSchema,
  actor: z.object({
    language: z.literal("en"), name: label, voice: label, attitude: label, difficulty: difficultySchema,
    delivery: line, opening: line, situation: line,
    facts: z.array(factSchema.omit({clinician_truth:true})), reactions: z.array(reactionSchema),
    missing_detail_reply: line,
  }),
});
export type AssignmentReview = z.infer<typeof assignmentSchema>;
export const statsSchema = z.object({
  path_id: id, publication_id: id, step_id: id, attempt_count: count, in_progress: count,
  ended_by_student: count, objectives_completed: count.default(0), interrupted: count, failed_to_start: count,
  objectives: z.array(z.object({objective_id: id, label: line, demonstrated: count, assessable: count,
    cannot_assess: count, awaiting_or_failed_review: count})),
});

const resultStepSchema = z.object({step_id: id, title: label, mode: stepSchema.shape.mode});
const resultAttemptSchema = attemptSchema.pick({
  id: true, step_id: true, phase: true, outcome: true, review_status: true, created_at: true,
}).extend({
  score_percent: reviewSchema.shape.score_percent,
  assessable_count: count.nullable(),
  objective_count: count.nullable(),
  passed: z.boolean().nullable(),
});
export const studentResultsSchema = z.object({
  path_id: id,
  publication_id: id,
  step_id: id.nullable(),
  steps: z.array(resultStepSchema).max(32),
  summary: z.object({
    student_count: count,
    active_student_count: count,
    scored_attempt_count: count,
    average_score_percent: reviewSchema.shape.score_percent,
  }),
  items: z.array(z.object({
    student_id: z.string().regex(/^[a-f0-9]{64}$/),
    display_name: label.nullable(),
    attempt_count: count,
    passed_step_count: count,
    latest_attempt: resultAttemptSchema.nullable(),
  })),
  next_cursor: z.string().nullable(),
});
export type StudentResultsPage = z.infer<typeof studentResultsSchema>;

// Studio view contracts. The handoff records which transports implement these views.
export const pathSummarySchema = z.object({
  path_id: id, title: label, description: z.string(), practice_count: count, exam_count: count,
  status: z.enum(["draft", "published"]),
});
export const workspaceSchema = z.object({
  educator_id: label, display_name: label, current_path_id: id.nullable(), paths: z.array(pathSummarySchema), available_path_ids: z.array(id).default([]),
});
export const assetsSchema = z.object({
  voices: z.array(z.object({key: voiceSchema, label})),
  portraits: z.array(z.object({key: label, label})),
  attitudes: z.array(attitudeSchema), difficulties: z.array(difficultySchema),
});
export type Assets = z.infer<typeof assetsSchema>;
export const attemptPageSchema = z.object({items: z.array(attemptSchema), next_cursor: z.string().nullable()});
export type Character = z.infer<typeof characterSchema>;
export type Difficulty = z.infer<typeof difficultySchema>;
export type CaseSource = z.infer<typeof caseSchema>;
export type Objective = z.infer<typeof objectiveSchema>;
export type Step = z.infer<typeof stepSchema>;
export type PathDraft = z.infer<typeof pathDraftSchema>;
export type Lesson = z.infer<typeof lessonSchema>;
export type DraftView = z.infer<typeof draftViewSchema> & { legacyStructure?: true };
export type Publication = z.infer<typeof publicationSchema>;

export function orderStepsByLesson(draft: PathDraft) {
  const positions = new Map(draft.lessons.map((lesson, index) => [lesson.id, index]))
  return {
    ...draft,
    steps: [...draft.steps].sort((a, b) => (positions.get(a.lesson_id) ?? Infinity) -
      (positions.get(b.lesson_id) ?? Infinity) || Number(a.mode === "exam") - Number(b.mode === "exam")),
  }
}
export type Brief = z.infer<typeof briefSchema>;
export type Attempt = z.infer<typeof attemptSchema>;
export type AttemptPage = z.infer<typeof attemptPageSchema>;
export type Detail = z.infer<typeof detailSchema>;
export type Transcript = z.infer<typeof transcriptSchema>;
export type Stats = z.infer<typeof statsSchema>;
export type Workspace = z.infer<typeof workspaceSchema>;
export type PathSummary = z.infer<typeof pathSummarySchema>;

export function summarizeCourseDraft(saved: DraftView): PathSummary {
  const practiceCount = saved.draft.steps.filter(step => step.mode === "practice").length;
  return {
    path_id: saved.path_id, title: saved.draft.title, description: saved.draft.description,
    practice_count: practiceCount, exam_count: saved.draft.steps.length - practiceCount, status: "draft",
  };
}
export type FieldIssue = { path: string; code: string; message: string };
