import { afterEach, describe, expect, it, vi } from "vitest"
import { incomplete, saved, workspace } from "../../tests/fixtures/studio"
import { readCoursesLocation, resolveCourseSelection, writeCoursesLocation } from "./course-location"

afterEach(() => vi.unstubAllGlobals())

describe("course navigation", () => {
  it("resolves a selected step under its current lesson and falls back after deletion", () => {
    const [first, second] = saved.draft.lessons
    const step = saved.draft.steps.find(step => step.lesson_id === second.id)!
    expect(resolveCourseSelection(saved.draft, first.id, step.id)).toEqual({ lesson: second, step })
    expect(resolveCourseSelection(saved.draft, first.id, incomplete.path_id)).toEqual({ lesson: first, step: undefined })
    expect(resolveCourseSelection(saved.draft, incomplete.path_id, null)).toEqual({ lesson: undefined, step: undefined })
  })

  it("restores only an authorized course for the signed-in educator and clears it on logout", () => {
    const storage = new Map<string, string>()
    vi.stubGlobal("sessionStorage", {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => storage.set(key, value),
      removeItem: (key: string) => storage.delete(key),
    })
    const location = { pathId: incomplete.path_id, lessonId: null, stepId: null }
    writeCoursesLocation(workspace.educator_id, location)
    expect(readCoursesLocation(workspace)).toEqual(location)
    expect(readCoursesLocation({ ...workspace, educator_id: "different-educator" })).toBeNull()
    expect(readCoursesLocation({ ...workspace, paths: workspace.paths.slice(0, 1) })).toBeNull()

    writeCoursesLocation(workspace.educator_id, "catalogue")
    expect(readCoursesLocation(workspace)).toBe("catalogue")
    expect(readCoursesLocation({ ...workspace, paths: [] })).toBe("catalogue")
    expect(readCoursesLocation({ ...workspace, educator_id: "different-educator" })).toBeNull()

    writeCoursesLocation(workspace.educator_id, null)
    expect(readCoursesLocation(workspace)).toBeNull()
  })
})
