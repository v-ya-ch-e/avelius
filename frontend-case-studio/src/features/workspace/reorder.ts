import { orderStepsByLesson, type PathDraft } from "../../lib/contracts"

export type SortItem = { kind: "lesson" | "step"; id: string }
export type SortPosition = { lessonId: string | null; index: number }

export function samePosition(a: SortPosition | null, b: SortPosition | null) {
  return a === b || (a?.lessonId === b?.lessonId && a?.index === b?.index)
}

export function sortPositions(draft: PathDraft, item: SortItem) {
  if (item.kind === "lesson") {
    return draft.lessons.map((_, index) => ({ lessonId: null, index }))
  }
  return draft.lessons.flatMap(lesson => {
    const siblings = draft.steps.filter(step =>
      step.lesson_id === lesson.id && step.mode === "practice" && step.id !== item.id)
    return Array.from({ length: siblings.length + 1 }, (_, index) => ({ lessonId: lesson.id, index }))
  })
}

export function originalPosition(draft: PathDraft, item: SortItem): SortPosition | null {
  if (item.kind === "lesson") {
    const index = draft.lessons.findIndex(lesson => lesson.id === item.id)
    return index < 0 ? null : { lessonId: null, index }
  }
  const moving = draft.steps.find(step => step.id === item.id && step.mode === "practice")
  if (!moving) return null
  const { lesson_id: lessonId } = moving
  return {
    lessonId,
    index: draft.steps.filter(step => step.lesson_id === lessonId && step.mode === "practice")
      .findIndex(step => step.id === item.id),
  }
}

export function reorderDraft(draft: PathDraft, item: SortItem, target: SortPosition) {
  const origin = originalPosition(draft, item)
  if (!origin || samePosition(origin, target) || !sortPositions(draft, item).some(p => samePosition(p, target))) return null

  if (item.kind === "lesson") {
    const lessons = [...draft.lessons]
    const [moving] = lessons.splice(origin.index, 1)
    lessons.splice(target.index, 0, moving)
    const finalLesson = lessons.at(-1)!
    const steps = draft.steps.map(step => step.mode === "exam" && step.lesson_id !== finalLesson.id
      ? { ...step, lesson_id: finalLesson.id } : step)
    return orderStepsByLesson({ ...draft, lessons, steps })
  }

  const lessonId = target.lessonId!
  const moving = draft.steps.find(step => step.id === item.id)!
  const steps = draft.steps.filter(step => step.id !== moving.id)
  const members = steps.filter(step => step.lesson_id === lessonId)
  const before = members.filter(step => step.mode === "practice")[target.index]
    ?? members.find(step => step.mode === "exam")
  steps.splice(before ? steps.indexOf(before) : steps.length, 0, { ...moving, lesson_id: lessonId })
  return orderStepsByLesson({ ...draft, steps })
}
