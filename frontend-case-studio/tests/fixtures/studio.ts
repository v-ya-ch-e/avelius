import wire from "../../../backend/contracts/avelius_contracts/fixtures/v2/path.json";
import {
  attemptSchema, characterSchema, detailSchema, draftViewSchema, publicationSchema,
  publicPathSchema, transcriptSchema, workspaceSchema,
} from "../../src/lib/contracts";

export const characters = characterSchema.array().parse(wire.characters);
export const publication = publicationSchema.parse(wire.publication);
const lessons = [
  { id: wire.draft.steps[0].id, title: "Chronic disease care" },
  { id: wire.draft.steps[1].id, title: "Follow-up care" },
];
const steps = wire.draft.steps.map((step, i) => ({...step, lesson_id: lessons[Math.min(i, 1)].id}));
export const saved = draftViewSchema.parse({
  checks: [], path_id: publication.path_id, draft_revision: publication.draft_revision,
  draft: {...wire.draft, lessons, steps},
  current_publication_id: publication.publication_id,
});
export const secondPathId = "00000000-0000-0000-0000-000000008002";
export const incomplete = draftViewSchema.parse({
  checks: [{path:"/draft/steps/0/case_id",code:"required",message:"Select a case."}], path_id: secondPathId, draft_revision: 1, current_publication_id: null,
  draft: { ...saved.draft, title: "Discharge conversations", cases: [], lessons: lessons.slice(1),
    steps: [{ ...saved.draft.steps.at(-1), case_id: null, character_id: null, character_revision: null, objectives: [] }] },
});
export const workspace = workspaceSchema.parse({
  educator_id: "educator-fixture", display_name: "Alex Morgan", current_path_id: saved.path_id,
  paths: [saved, incomplete].map(d => ({
    path_id: d.path_id, title: d.draft.title, description: d.current_publication_id ? "Patient interview practice" : "Teach-back after an appointment",
    practice_count: d.draft.steps.filter(s => s.mode === "practice").length,
    exam_count: 1, status: d.current_publication_id ? "published" : "draft",
  })),
});
export const emptyWorkspace = workspaceSchema.parse({...workspace, current_path_id:null, paths:[]});
export const newCharacter = characterSchema.parse({...characters[0], id:"00000000-0000-0000-0000-000000008003", name:"Sam Green"});
export const stale = {error:{code:"stale_draft",message:"Reload the saved draft.",fields:[],current_revision:saved.draft_revision + 1}};
export const preview = publicPathSchema.parse({...wire.path, publication_id: null,
  lessons: lessons.map(lesson => ({
    ...lesson, step_ids: steps.filter(step => step.lesson_id === lesson.id).map(step => step.id),
  })),
  steps: wire.path.steps.map(s => ({...s, publication_id:null}))});
export const attempt = attemptSchema.parse({...wire.attempt, started_at:wire.attempt.created_at, ended_at:"2026-11-28T12:03:00Z",
  duration_ms:180000, phase:"ended", outcome:"ended_by_student", closure:"confirmed",
  transcript_status:"complete", transcript_revision:1, review_status:"available"});
const pin = {path_id: saved.path_id, step_id: attempt.step_id, publication_id: publication.publication_id,
  draft_revision:saved.draft_revision, case_id:saved.draft.steps[0].case_id, case_revision:1,
  character_id:saved.draft.steps[0].character_id, character_revision:1,
  provider_config_version:"fixture-v2", reviewer_policy_version:"fixture-rubric-v2"};
export const completed = detailSchema.parse({attempt,review:wire.review,passed:true,pin});
export const transcript = transcriptSchema.parse(wire.transcript);
export const correctedTranscript = transcriptSchema.parse({...transcript,revision:2,turns:[{
  ...transcript.turns[0],text:"Could you repeat that?", verified_prefix_chars:22,
}]});
export const corrected = detailSchema.parse({attempt:{...attempt,transcript_status:"partial",
  transcript_revision:2,review_status:"preparing"},review:null,passed:null,pin});
