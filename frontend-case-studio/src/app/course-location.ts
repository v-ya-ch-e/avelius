import { z } from "zod"
import type { PathDraft, Workspace } from "../lib/contracts"

const storedLocation = z.object({
  educatorId: z.string(),
  pathId: z.guid(),
  lessonId: z.guid().nullable(),
  stepId: z.guid().nullable(),
})
export type CourseLocation = Omit<z.infer<typeof storedLocation>, "educatorId">
const storageKey = "avelius.studio.course-location"

export function courseLocationFor(location: CourseLocation | null, workspace: Workspace) {
  return location && workspace.paths.some(path => path.path_id === location.pathId) ? location : null
}

export function resolveCourseSelection(draft: PathDraft, lessonId: string | null, stepId: string | null) {
  const step = draft.steps.find(step => step.id === stepId)
  const lesson = draft.lessons.find(lesson => lesson.id === (step?.lesson_id ?? lessonId))
  return { lesson, step }
}

export function readCourseLocation(workspace: Workspace): CourseLocation | null {
  try {
    const stored = storedLocation.safeParse(JSON.parse(sessionStorage.getItem(storageKey) ?? "null"))
    if (stored.success && stored.data.educatorId === workspace.educator_id) {
      const { pathId, lessonId, stepId } = stored.data
      return courseLocationFor({ pathId, lessonId, stepId }, workspace)
    }
  } catch {
    // The current tab can still remember the location in memory.
  }
  return null
}

export function writeCourseLocation(educatorId: string, location: CourseLocation | null) {
  try {
    if (location) sessionStorage.setItem(storageKey, JSON.stringify({ educatorId, ...location }))
    else sessionStorage.removeItem(storageKey)
  } catch {
    // Storage is optional for sidebar navigation.
  }
}
