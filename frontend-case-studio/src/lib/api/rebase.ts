import {orderStepsByLesson, pathDraftSchema, type DraftView, type PathDraft} from "../contracts";
import {requireMatch} from "./http";

const equal = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
function object(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}
type Identified = Record<string,unknown> & {id:string};
function identified(rows: unknown[]): rows is Identified[] {
  return rows.every(row => object(row) && typeof row.id === "string");
}

/** A proposed reapply. The user reviews conflicts before saving against the new head. */
export function rebaseDraft(opened: DraftView, pending: PathDraft, latest: DraftView) {
  requireMatch(opened.path_id === latest.path_id);
  const conflicts: string[] = [];
  function merge(base: unknown, edit: unknown, head: unknown, path: string): unknown {
    if (equal(base, edit) || equal(head, edit)) return head;
    if (equal(base, head)) return edit;
    if (Array.isArray(base) && Array.isArray(edit) && Array.isArray(head) &&
        identified(base) && identified(edit) && identified(head)) {
      const baseIds = base.map(r => r.id);
      const editedIds = edit.map(r => r.id);
      const headIds = head.map(r => r.id);
      let order = [...headIds];
      if (!equal(baseIds, editedIds)) {
        if (!equal(baseIds, headIds) && !equal(editedIds, headIds)) conflicts.push(path + "/order");
        order = [...editedIds];
        // Keep remotely inserted rows next to their nearest surviving successor.
        headIds.forEach((id, i) => {
          if (baseIds.includes(id) || order.includes(id)) return;
          const next = headIds.slice(i + 1).find(key => order.includes(key));
          order.splice(next ? order.indexOf(next) : order.length, 0, id);
        });
      }
      for (const old of base) {
        if (!editedIds.includes(old.id)) {
          const remote = head.find(r => r.id === old.id);
          if (remote && !equal(old, remote)) conflicts.push(path + "/" + old.id);
        } else if (!headIds.includes(old.id)) {
          const edited = edit.find(r => r.id === old.id);
          if (equal(old, edited)) order = order.filter(id => id !== old.id);
          else if (!order.includes(old.id)) order.splice(Math.min(editedIds.indexOf(old.id), order.length), 0, old.id);
        }
      }
      return order.map(id => merge(base.find(r => r.id === id), edit.find(r => r.id === id),
        head.find(r => r.id === id), path + "/" + id)).filter(value => value !== undefined);
    }
    if (object(base) && object(edit) && object(head)) {
      const result: Record<string,unknown> = {...head};
      for (const key of Object.keys(edit)) {
        result[key] = key === "revision" ? head[key] : merge(base[key], edit[key], head[key], path + "/" + key);
      }
      return result;
    }
    conflicts.push(path);
    return edit;
  }
  const draft = pathDraftSchema.parse(merge(opened.draft, pending, latest.draft, "/draft"));
  for (const step of draft.steps) {
    if (draft.lessons.some(lesson => lesson.id === step.lesson_id)) continue;
    const restored = [...pending.lessons, ...latest.draft.lessons].find(lesson => lesson.id === step.lesson_id);
    if (restored) {
      draft.lessons.push(restored);
      conflicts.push("/draft/lessons/" + restored.id);
    }
  }
  const deletedCaseIds = new Set(opened.draft.cases
    .filter(source => !pending.cases.some(row => row.id === source.id)).map(source => source.id));
  if (deletedCaseIds.size) {
    for (const step of draft.steps) {
      if (step.case_id && deletedCaseIds.has(step.case_id) && !draft.cases.some(source => source.id === step.case_id)) {
        const restored = latest.draft.cases.find(source => source.id === step.case_id);
        if (restored) {
          draft.cases.push(restored);
          conflicts.push(`/draft/steps/${step.id}/case_id`);
        }
      }
      const openedCase = opened.draft.steps.find(row => row.id === step.id)?.case_id;
      if (step.case_id || !openedCase || !deletedCaseIds.has(openedCase)) continue;
      for (const objective of step.objectives) {
        if (!objective.fact_ids.length && !objective.reaction_ids.length) continue;
        objective.fact_ids = [];
        objective.reaction_ids = [];
        conflicts.push(`/draft/steps/${step.id}/objectives/${objective.id}`);
      }
    }
  }
  return {draft: orderStepsByLesson(draft), conflicts};
}
