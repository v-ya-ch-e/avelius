import { z } from "zod";
import { draftViewSchema, pathDraftSchema, publicPathSchema, stepSchema, type PathDraft } from "../contracts";
import { StudioError } from "./http";

const legacyStep = stepSchema.omit({ lesson_id: true }).extend({
  lesson_id: z.never().optional(),
  clinical_area: z.string().trim().min(1).max(160).optional(),
});

// Match the server's migration rule for flat course revisions. Repeated areas
// remain separate lessons when another area appeared between them.
function groupByArea(steps: { id: string; area?: string | null }[]) {
  const lessons: { id: string; title: string; step_ids: string[] }[] = [];
  for (const { id, area } of steps) {
    const title = area ?? "General practice";
    const last = lessons.at(-1);
    if (last?.title === title) last.step_ids.push(id);
    else lessons.push({ id, title, step_ids: [id] });
  }
  return lessons;
}

const flatDraft = draftViewSchema.extend({
  draft: pathDraftSchema.omit({ lessons: true }).extend({
    lessons: z.never().optional(),
    steps: z.array(legacyStep).max(32),
  }),
}).transform(({ draft, ...view }): z.input<typeof draftViewSchema> => {
  const groups = groupByArea(draft.steps.map(step => ({ id: step.id, area: step.clinical_area })));
  const memberships = new Map(groups.flatMap(lesson => lesson.step_ids.map(id => [id, lesson.id] as const)));
  return {
    ...view,
    draft: {
      ...draft,
      lessons: groups.map(({ id, title }) => ({ id, title })),
      steps: draft.steps.map(step => ({ ...step, lesson_id: memberships.get(step.id) ?? step.id })),
    },
  };
}).pipe(draftViewSchema).transform(view => ({ ...view, legacyStructure: true as const }));

const flatPublicPath = z.strictObject({
  ...publicPathSchema.shape,
  lessons: z.never().optional(),
}).transform(path => ({
  ...path,
  lessons: groupByArea(path.steps.map(step => ({ id: step.step_id, area: step.clinical_area }))),
})).pipe(publicPathSchema);

export const draftReadSchema = z.union([draftViewSchema, flatDraft]);
export const previewReadSchema = z.union([publicPathSchema, flatPublicPath]);

export function flattenCourseDraft({ lessons, steps, ...draft }: PathDraft) {
  const titles = new Map(lessons.map(lesson => [lesson.id, lesson.title]));
  const wireSteps = steps.map(({ lesson_id, ...step }) => ({ ...step, clinical_area: titles.get(lesson_id) }));
  const groups = groupByArea(wireSteps.map(step => ({ id: step.id, area: step.clinical_area })));

  const roundTrips = groups.length === lessons.length && groups.every((group, i) => {
    const lesson = lessons[i];
    const members = steps.filter(step => step.lesson_id === lesson.id);
    return group.title === lesson.title && group.step_ids.length === members.length
      && members.every((step, index) => step.id === group.step_ids[index]);
  });
  if (!roundTrips) {
    throw new StudioError(422, "course_structure_requires_upgrade", [], undefined, undefined,
      "This server requires each lesson to have a step and adjacent lessons to have different names.");
  }
  return { ...draft, steps: wireSteps };
}
