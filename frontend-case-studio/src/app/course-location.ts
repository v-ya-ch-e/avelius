import { z } from "zod"
import type { PathDraft, Workspace } from "../lib/contracts"

const courseLocation = z.object({
  pathId: z.guid(),
  lessonId: z.guid().nullable(),
  stepId: z.guid().nullable(),
})
const storedLocation = z.union([
  courseLocation.extend({ educatorId: z.string() }),
  z.object({ educatorId: z.string(), catalogue: z.literal(true) }),
])
export type CoursesLocation = z.infer<typeof courseLocation> | "catalogue"
type CoursesLocationMode = "account" | "legacy"
const storageKey = "avelius.studio.course-location"

function locationStorage(mode: CoursesLocationMode, subject: string) {
  return mode === "account"
    ? { storage: localStorage, key: `${storageKey}.account.${encodeURIComponent(subject)}` }
    : { storage: sessionStorage, key: storageKey }
}

export function coursesLocationFor(location: CoursesLocation | null, workspace: Workspace) {
  if (location === "catalogue") return location
  return location && workspace.paths.some(path => path.path_id === location.pathId) ? location : null
}

export function resolveCourseSelection(draft: PathDraft, lessonId: string | null, stepId: string | null) {
  const step = draft.steps.find(step => step.id === stepId)
  const lesson = draft.lessons.find(lesson => lesson.id === (step?.lesson_id ?? lessonId))
  return { lesson, step }
}

export function readCoursesLocation(mode: CoursesLocationMode, workspace: Workspace): CoursesLocation | null {
  try {
    const { storage, key } = locationStorage(mode, workspace.educator_id)
    const stored = storedLocation.safeParse(JSON.parse(storage.getItem(key) ?? "null"))
    if (stored.success && stored.data.educatorId === workspace.educator_id) {
      if ("catalogue" in stored.data) return "catalogue"
      const { pathId, lessonId, stepId } = stored.data
      return coursesLocationFor({ pathId, lessonId, stepId }, workspace)
    }
  } catch {
    // The current tab can still remember the location in memory.
  }
  return null
}

export function writeCoursesLocation(mode: CoursesLocationMode, educatorId: string, location: CoursesLocation | null) {
  try {
    const { storage, key } = locationStorage(mode, educatorId)
    if (location) {
      const stored = location === "catalogue" ? { educatorId, catalogue: true } : { educatorId, ...location }
      storage.setItem(key, JSON.stringify(stored))
    } else {
      storage.removeItem(key)
    }
  } catch {
    // Storage is optional for sidebar navigation.
  }
}
