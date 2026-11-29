import { afterEach, describe, expect, it, vi } from "vitest"
import { incomplete, saved, workspace } from "../../tests/fixtures/studio"
import { readCoursesLocation, resolveCourseSelection, writeCoursesLocation } from "./course-location"

afterEach(() => vi.unstubAllGlobals())

function stubStorage(name: "localStorage" | "sessionStorage") {
  const storage = new Map<string, string>()
  vi.stubGlobal(name, {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
    removeItem: (key: string) => storage.delete(key),
  })
  return storage
}

describe("course navigation", () => {
  it("resolves a selected step under its current lesson and falls back after deletion", () => {
    const [first, second] = saved.draft.lessons
    const step = saved.draft.steps.find(step => step.lesson_id === second.id)!
    expect(resolveCourseSelection(saved.draft, first.id, step.id)).toEqual({ lesson: second, step })
    expect(resolveCourseSelection(saved.draft, first.id, incomplete.path_id)).toEqual({ lesson: first, step: undefined })
    expect(resolveCourseSelection(saved.draft, incomplete.path_id, null)).toEqual({ lesson: undefined, step: undefined })
  })

  it("retains the legacy tab storage format and scopes the route to the educator", () => {
    const storage = stubStorage("sessionStorage")
    const location = { pathId: incomplete.path_id, lessonId: null, stepId: null }
    storage.set("avelius.studio.course-location", JSON.stringify({ educatorId: workspace.educator_id, ...location }))
    expect(readCoursesLocation("legacy", workspace)).toEqual(location)
    expect(readCoursesLocation("legacy", { ...workspace, educator_id: "different-educator" })).toBeNull()
    expect(readCoursesLocation("legacy", { ...workspace, paths: workspace.paths.slice(0, 1) })).toBeNull()

    writeCoursesLocation("legacy", workspace.educator_id, "catalogue")
    expect(readCoursesLocation("legacy", workspace)).toBe("catalogue")
    expect(readCoursesLocation("legacy", { ...workspace, paths: [] })).toBe("catalogue")
    expect(readCoursesLocation("legacy", { ...workspace, educator_id: "different-educator" })).toBeNull()

    writeCoursesLocation("legacy", workspace.educator_id, null)
    expect(readCoursesLocation("legacy", workspace)).toBeNull()
  })

  it("restores the most recent authorized account route from browser storage across fresh tabs", () => {
    const local = stubStorage("localStorage")
    stubStorage("sessionStorage")
    const first = { pathId: saved.path_id, lessonId: null, stepId: null }
    const second = { pathId: incomplete.path_id, lessonId: null, stepId: null }
    const other = { ...workspace, educator_id: "different-educator" }

    writeCoursesLocation("legacy", workspace.educator_id, "catalogue")
    expect(readCoursesLocation("account", workspace)).toBeNull()
    writeCoursesLocation("account", workspace.educator_id, first)
    writeCoursesLocation("account", workspace.educator_id, second)
    expect(readCoursesLocation("legacy", workspace)).toBe("catalogue")

    stubStorage("sessionStorage")
    expect(readCoursesLocation("account", workspace)).toEqual(second)
    expect(readCoursesLocation("legacy", workspace)).toBeNull()
    expect(readCoursesLocation("account", { ...workspace, paths: workspace.paths.slice(0, 1) })).toBeNull()
    expect(readCoursesLocation("account", other)).toBeNull()

    writeCoursesLocation("account", other.educator_id, first)
    writeCoursesLocation("account", workspace.educator_id, "catalogue")
    expect(readCoursesLocation("account", { ...workspace, paths: [] })).toBe("catalogue")
    expect(readCoursesLocation("account", other)).toEqual(first)

    writeCoursesLocation("account", workspace.educator_id, null)
    expect(readCoursesLocation("account", workspace)).toBeNull()
    expect(readCoursesLocation("account", other)).toEqual(first)
    expect(local.size).toBe(1)
  })
})
