"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useCallback, useEffect, useState } from "react"
import { StudioNotification } from "@/components/studio-notifications"
import { Button } from "@/components/ui/button"
import { CreateCourseAction, StudioWorkspace } from "./studio-workspace"
import { useStudioRead } from "@/lib/api"
import { CharacterGrid, CharacterSettings, newCharacter } from "@/features/characters"
import { PathsCatalogue, builderHref } from "@/features/workspace"
import { EditCourseDetails } from "@/features/workspace/course-details"
import { summarizeCourseDraft, type Assets, type Character, type PathSummary } from "@/lib/contracts"
import { useStudio } from "./studio-session"
import { WorkspaceLoading, WorkspaceLoadingPage, WorkspaceLoadingToolbar } from "./workspace-loading"

export function WorkspaceEntry() {
  const { workspace: { current_path_id: currentPathId }, resumeCoursesHref } = useStudio()
  const href = resumeCoursesHref ?? (currentPathId ? builderHref(currentPathId) : "/paths/")
  const router = useRouter()
  useEffect(() => {
    router.replace(href)
  }, [router, href])
  return <WorkspaceLoadingPage message="Opening workspace…" layout={href.startsWith("/builder/") ? "builder" : "list"} />
}
export function ReturnToCourses() {
  const router = useRouter()
  useEffect(() => {
    router.replace("/paths/")
  }, [router])
  return <WorkspaceLoadingPage message="Opening courses…" layout="list" />
}
export function Feedback({
  message,
  retry,
  back = false,
}: {
  message: string
  retry?: () => void
  back?: boolean
}) {
  return (
    <div className="grid justify-items-start gap-4 rounded-xl border bg-secondary p-5">
      <p role={retry || back ? "alert" : "status"}>{message}</p>
      {retry && (
        <Button variant="outline" onClick={retry}>
          Retry
        </Button>
      )}
      {back && (
        <Link className="underline" href="/paths/">
          Return to courses
        </Link>
      )}
    </div>
  )
}
export function PathsRoute() {
  const { api, workspace, pending, remember, recordPath, rememberCoursesLocation, readEditor, rememberEditor } = useStudio()
  const [editor, setEditor] = useState<{ pathId: string; trigger: HTMLButtonElement | null } | null>(() => {
    if (pending?.kind === "course-details" && workspace.paths.some(path => path.path_id === pending.pathId)) {
      return { pathId: pending.pathId, trigger: null }
    }
    const saved = readEditor()
    return saved?.kind === "course-details" && saved.source === "catalogue"
      ? { pathId: saved.pathId, trigger: null } : null
  })
  const [updated, setUpdated] = useState<Record<string, PathSummary>>({})
  const [saveCount, setSaveCount] = useState(0)
  useEffect(() => { rememberCoursesLocation("catalogue") }, [rememberCoursesLocation])
  const paths = useStudioRead(workspace.educator_id, (s) => api.workspace(s))
  const loading = paths.state === "loading"
  const ready = paths.state === "ready"
  const empty = ready && paths.data.paths.length === 0
  const rows = (paths.data?.paths ?? []).map(course => updated[course.path_id] ?? course)
  const editedCourse = ready && rows.find(course => course.path_id === editor?.pathId)
  const restored = pending?.kind === "course-details" && pending.pathId === editor?.pathId ? pending.details : undefined
  const restoredPathId = restored && !editor?.trigger && editedCourse ? editedCourse.path_id : undefined
  useEffect(() => {
    if (restoredPathId) rememberEditor({ kind: "course-details", pathId: restoredPathId, source: "catalogue" })
  }, [restoredPathId, rememberEditor])
  function closeEditor() {
    remember(null)
    rememberEditor(null)
    setEditor(null)
  }
  return (
    <StudioWorkspace location="paths" loading={loading} toolbar={ready && !empty ? <CreateCourseAction /> : undefined}>
      {loading ? <WorkspaceLoading message="Loading courses…" /> : <PathsCatalogue
        paths={rows} error={paths.error?.message} onRetry={paths.reload}
        onEdit={(course, trigger) => {
          rememberEditor({ kind: "course-details", pathId: course.path_id, source: "catalogue" })
          setEditor({ pathId: course.path_id, trigger })
        }}
        emptyAction={empty ? <CreateCourseAction firstCourse /> : undefined}
      />}
      {saveCount > 0 && <StudioNotification key={saveCount} message="Course details saved." />}
      {editor && editedCourse && <EditCourseDetails key={editedCourse.path_id} api={api} course={editedCourse} returnFocus={editor.trigger}
        restored={restored} onPending={details => remember(details ? { kind: "course-details", pathId: editedCourse.path_id, details } : null)}
        onCancel={closeEditor} onSaved={saved => {
          const summary = summarizeCourseDraft(saved)
          setUpdated(current => ({ ...current, [summary.path_id]: summary }))
          recordPath(saved)
          setSaveCount(count => count + 1)
          closeEditor()
        }} />}
    </StudioWorkspace>
  )
}
export function CharactersRoute() {
  const { api, workspace, rememberEditor } = useStudio()
  const read = useStudioRead(workspace.educator_id, (s) => Promise.all([api.characters(s), api.assets(s)]))
  const [focusId, setFocusId] = useState<string>()
  const [add, setAdd] = useState(0)
  const [saveCount, setSaveCount] = useState(0)
  return (
    <StudioWorkspace
      location="characters"
      loading={read.state === "loading"}
      toolbar={read.state === "loading" ? <WorkspaceLoadingToolbar layout="cards" /> : undefined}
      onAddCharacter={read.state === "ready" ? () => {
        rememberEditor({ kind: "character", characterId: null })
        setAdd(n => n + 1)
      } : undefined}
    >
      {saveCount > 0 && <StudioNotification key={saveCount} message="Character saved." />}
      {read.state === "error" ? <Feedback message={read.error.message} retry={read.reload} />
        : read.state !== "ready" ? <WorkspaceLoading message="Loading characters…" layout="cards" />
        : (
          <CharactersScreen
            characters={read.data[0]}
            assets={read.data[1]}
            add={add}
            focusId={focusId}
            onCloseAdd={() => setAdd(0)}
            onSaved={(id) => {
              setFocusId(id)
              setSaveCount(count => count + 1)
              setAdd(0)
              read.reload()
            }}
          />
        )}
    </StudioWorkspace>
  )
}
function CharactersScreen({
  characters,
  assets,
  add,
  focusId,
  onCloseAdd,
  onSaved,
}: {
  characters: Character[]
  assets: Assets
  add: number
  focusId?: string
  onCloseAdd: () => void
  onSaved: (id: string) => void
}) {
  const { api, pending, remember, readEditor, rememberEditor } = useStudio()
  const [edit, setEdit] = useState<{
    initial: Character
    isNew: boolean
    focus: HTMLElement | null
    restored?: Character
  } | null>(() => {
    if (pending?.kind === "character" && (pending.isNew || characters.some(c => c.id === pending.initial.id))) {
      return { initial: pending.initial, isNew: pending.isNew, focus: null, restored: pending.value }
    }
    const saved = readEditor()
    if (saved?.kind !== "character") return null
    if (!saved.characterId) return { initial: newCharacter(assets), isNew: true, focus: null }
    const initial = characters.find(c => c.id === saved.characterId)
    return initial ? { initial, isNew: false, focus: null } : null
  })
  const [seenAdd, setSeenAdd] = useState(0)
  if (add !== seenAdd) {
    setSeenAdd(add)
    if (add)
      setEdit({ initial: newCharacter(assets), isNew: true, focus: document.activeElement as HTMLElement })
  }
  const isNew = edit?.isNew ?? false
  const record = useCallback(
    (initial: Character, value: Character | null) =>
      remember(value ? { kind: "character", isNew, initial, value } : null),
    [remember, isNew],
  )
  return (
    <>
      <CharacterGrid
        focusId={focusId}
        characters={characters}
        assets={assets}
        onEdit={(initial, focus) => {
          rememberEditor({ kind: "character", characterId: initial.id })
          setEdit({ initial, isNew: false, focus })
        }}
      />
      {edit && (
        <CharacterSettings
          key={edit.initial.id}
          initial={edit.initial}
          isNew={edit.isNew}
          assets={assets}
          returnFocus={edit.focus}
          restored={edit.restored}
          onPending={record}
          onCancel={() => {
            remember(null)
            rememberEditor(null)
            setEdit(null)
            onCloseAdd()
          }}
          readCurrent={(id) => api.character(id)}
          onSave={async (c, create) => {
            await api.saveCharacter(c, create)
            remember(null)
            rememberEditor(null)
            onSaved(c.id)
          }}
        />
      )}
    </>
  )
}
