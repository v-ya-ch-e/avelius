import { orderStepsByLesson, type Lesson, type PathDraft } from "../../lib/contracts"

export type LessonEdits = Partial<Pick<Lesson, "title" | "description">>

export function applyLessonEdits(draft: PathDraft, id: string, edits: LessonEdits) {
  const lessons = [...draft.lessons]
  const index = lessons.findIndex(item => item.id === id)
  const current = lessons[index]
  const lesson = {
    id,
    title: edits.title?.trim() ?? current?.title ?? "",
    description: edits.description?.trim() ?? current?.description,
  }
  if (current) {
    lessons[index] = lesson
  } else {
    const examLesson = draft.steps.find(step => step.mode === "exam")?.lesson_id
    const examIndex = lessons.findIndex(item => item.id === examLesson)
    lessons.splice(examIndex < 0 ? lessons.length : examIndex, 0, lesson)
  }
  return orderStepsByLesson({ ...draft, lessons })
}
