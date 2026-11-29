"use client"

import { useCallback, useEffect, useRef, useState } from "react"
import { useSearchParams, useRouter } from "next/navigation"
import { PencilLine, UserPlus } from "lucide-react"
import { StudioNotification } from "@/components/studio-notifications"
import { Button } from "@/components/ui/button"
import { StepEditor } from "@/features/steps"
import { locateIssue } from "@/features/steps/model"
import type { ScenarioLocation } from "@/features/assignment/model"
import { BuilderToolbar, CourseBuilder, builderHref } from "@/features/workspace"
import { CourseBreadcrumb } from "@/features/workspace/course-breadcrumb"
import { ExpandableDescription } from "@/features/workspace/expandable-description"
import { EditCourseDetails, type CourseDetailsEdits } from "@/features/workspace/course-details"
import { InviteDialog } from "@/features/workspace/invite-dialog"
import styles from "@/features/workspace/workspace.module.css"
import { PublishDialog } from "@/features/publication"
import { StudioWorkspace } from "../studio-workspace"
import { useStudioRead, StudioError } from "@/lib/api"
import { summarizeCourseDraft, type Assets, type Character, type DraftView, type FieldIssue, type PathDraft } from "@/lib/contracts"
import { useStudio, type StepEdits } from "../studio-session"
import { resolveCourseSelection } from "../course-location"
import { stepEditorLocation } from "../editor-location"
import { Feedback, ReturnToCourses } from "../workspace-entry"
import { WorkspaceLoading, WorkspaceLoadingToolbar } from "../workspace-loading"

export function BuilderRoute() {
  const pathId = useSearchParams().get("path")
  const { api, workspace } = useStudio()
  const read = useStudioRead(pathId ? JSON.stringify([workspace.educator_id, pathId]) : null, (s) =>
    Promise.all([
      api.draft(pathId!, s).catch(error => {
        if (error instanceof StudioError && error.status === 404) return null
        throw error
      }),
      api.characters(s),
      api.assets(s),
    ]),
  )
  const pendingCourse = workspace.paths.find(path => path.path_id === pathId)
  const breadcrumbs = <CourseBreadcrumb items={[
    { label: "Courses", href: "/paths/" }, { label: pendingCourse?.title ?? "Course" },
  ]} />
  if (!pathId || read.state === "error") return <StudioWorkspace location="builder" breadcrumbs={breadcrumbs}>
    <Feedback message={read.error?.message ?? "Choose a course."} retry={read.error ? read.reload : undefined} back />
  </StudioWorkspace>
  if (read.state !== "ready") return <StudioWorkspace location="builder" breadcrumbs={breadcrumbs} loading
    toolbar={<WorkspaceLoadingToolbar layout="builder" />}>
    <WorkspaceLoading message="Loading course…" layout="builder" />
  </StudioWorkspace>

  const [initial, characters, assets] = read.data
  if (!initial) return <ReturnToCourses />
  return <BuilderScreen key={initial.path_id} initial={initial} characters={characters} assets={assets} />
}

type Overlay =
  | { kind: "publish"; focus: HTMLElement | null }
  | { kind: "invite"; focus: HTMLElement | null }
  | { kind: "details"; focus: HTMLElement | null }
  | {
      kind: "step"
      stepId: string | null
      lessonId?: string
      focus: HTMLElement | null
      restored?: StepEdits
      initialIssue?: FieldIssue
      scenario?: ScenarioLocation
    }
function BuilderScreen({
  initial,
  characters,
  assets,
}: {
  initial: DraftView
  characters: Character[]
  assets: Assets
}) {
  const { api, mode, pending, recordPath, remember, rememberCoursesLocation, readEditor, rememberEditor } = useStudio()
  const router = useRouter(),
    params = useSearchParams()
  const [saved, setSaved] = useState(initial)
  const [roster, setRoster] = useState(characters)
  const [overlay, setOverlay] = useState<Overlay | null>(() => {
    const location = readEditor()
    const savedStep = stepEditorLocation(location, initial.path_id, initial.draft)
    if (pending?.kind === "step" && pending.pathId === initial.path_id) {
      return { kind: "step", stepId: pending.editing, focus: null, restored: pending.draft,
        lessonId: savedStep?.lessonId, scenario: savedStep?.stepId === pending.editing ? savedStep.scenario : undefined }
    }
    if (pending?.kind === "course-details" && pending.pathId === initial.path_id) {
      return { kind: "details", focus: null }
    }
    if (savedStep) return { ...savedStep, focus: null }
    if (location?.kind === "course-details" && location.source === "builder" && location.pathId === initial.path_id) {
      return { kind: "details", focus: null }
    }
    return null
  })
  const [notice, setNotice] = useState("")
  const [problem, setProblem] = useState("")
  const [refreshingDraft, setRefreshingDraft] = useState(false)
  const [savingStructure, setSavingStructure] = useState(false)
  const structureWrite = useRef(false)
  const history = useStudioRead(JSON.stringify([saved.path_id, saved.current_publication_id]), (s) =>
    api.publications(saved.path_id, s),
  )
  const live = history.data?.find((p) => p.publication_id === saved.current_publication_id)
  const status =
    saved.current_publication_id === null
      ? "draft"
      : live
        ? saved.draft_revision === live.draft_revision && !saved.checks.length
          ? "published"
          : "draft"
        : null
  const { lesson, step } = resolveCourseSelection(saved.draft, params.get("lesson"), params.get("step"))
  const selected = step ?? (lesson ? undefined : saved.draft.steps[0])
  const lessonId = lesson?.id ?? null
  const stepId = step?.id ?? null
  useEffect(() => {
    rememberCoursesLocation({ pathId: saved.path_id, lessonId, stepId })
  }, [rememberCoursesLocation, saved.path_id, lessonId, stepId])
  const editing = overlay?.kind === "step" ? overlay.stepId : null
  const record = useCallback(
    (draft: StepEdits | null) =>
      remember(draft ? { kind: "step", pathId: initial.path_id, editing, draft } : null),
    [remember, initial.path_id, editing],
  )
  const recordDetails = useCallback(
    (details: CourseDetailsEdits | null) =>
      remember(details ? { kind: "course-details", pathId: initial.path_id, details } : null),
    [remember, initial.path_id],
  )
  function select(id: string, replace = false) {
    const href = builderHref(saved.path_id, id)
    if (replace) router.replace(href, { scroll: false })
    else router.push(href, { scroll: false })
  }
  function rememberStep(next: Extract<Overlay, { kind: "step" }>, scenario: ScenarioLocation | undefined) {
    const { stepId, lessonId } = next
    rememberEditor({ kind: "step", pathId: saved.path_id, stepId, lessonId, scenario })
  }
  function showEditor(next: Extract<Overlay, { kind: "step" | "details" }>) {
    if (next.kind === "step") rememberStep(next, next.scenario)
    else rememberEditor({ kind: "course-details", pathId: saved.path_id, source: "builder" })
    setOverlay(next)
  }
  function confirmPublication() {
    setProblem("")
    setNotice("")
    setOverlay({ kind: "publish", focus: document.activeElement as HTMLElement })
  }
  function edit(id: string | null, lessonId?: string) {
    setProblem("")
    setNotice("")
    showEditor({ kind: "step", stepId: id, lessonId, focus: document.activeElement as HTMLElement })
  }
  function cancel() {
    remember(null)
    rememberEditor(null)
    setOverlay(null)
  }
  async function refresh(signal?: AbortSignal) {
    const [head, people] = await Promise.all([api.draft(saved.path_id, signal), api.characters(signal)])
    signal?.throwIfAborted()
    setSaved(head)
    setRoster(people)
    return head
  }
  async function refreshFromNotification(button: HTMLButtonElement) {
    if (refreshingDraft || overlay || structureWrite.current) return
    setRefreshingDraft(true)
    let nextProblem = ""
    try {
      await refresh()
    } catch {
      nextProblem = "Draft unavailable. Try again."
    } finally {
      setRefreshingDraft(false)
    }
    if (nextProblem !== problem && button === document.activeElement) {
      document.getElementById("studio-content")?.focus({ preventScroll: true })
    }
    setProblem(nextProblem)
  }
  async function saveStructure(draft: PathDraft, revision: number, message: string) {
    if (structureWrite.current || revision !== saved.draft_revision) throw new StudioError(409)
    structureWrite.current = true
    setSavingStructure(true)
    setProblem("")
    setNotice("")
    if (selected && params.get("step") !== selected.id) select(selected.id, true)
    try {
      setSaved(await api.saveDraft(saved, draft))
      setNotice(message)
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "Could not save the course structure.")
      throw error
    } finally {
      structureWrite.current = false
      setSavingStructure(false)
    }
  }
  function repair(issue: FieldIssue, current: DraftView) {
    const { draft } = current
    const [, , collection, index] = issue.path.split("/")
    const row = /^\d+$/.test(index ?? "") ? Number(index) : undefined
    if (collection === "lessons" && row !== undefined) {
      const lesson = draft.lessons[row]
      setOverlay(null)
      setProblem(issue.message)
      if (lesson) requestAnimationFrame(() => document.getElementById(`add-step-${lesson.id}`)?.focus())
      return
    }
    if (issue.path === "/draft/steps" && !draft.steps.some(step => step.mode === "practice")) {
      if (draft.lessons.length) edit(null, draft.lessons[0].id)
      else {
        setOverlay(null)
        setProblem("Add a lesson and at least one practice step.")
        requestAnimationFrame(() => document.getElementById("add-lesson")?.focus())
      }
      return
    }
    const caseId = collection === "cases" && row !== undefined ? draft.cases[row]?.id : undefined
    const item = collection === "steps" && row !== undefined ? draft.steps[row]
      : caseId ? draft.steps.find(step => step.id === selected?.id && step.case_id === caseId)
        ?? draft.steps.find(step => step.case_id === caseId)
      : issue.path === "/draft/steps" ? draft.steps.find(step => step.id === selected?.id) ?? draft.steps.at(-1)
      : undefined
    if (!item) {
      setOverlay(null)
      setProblem(issue.message)
      return
    }
    const target = locateIssue(issue, draft, item.id)
    window.history.replaceState(null, "", builderHref(current.path_id, item.id))
    showEditor({
      kind: "step",
      stepId: item.id,
      focus: overlay?.focus ?? null,
      initialIssue: issue,
      scenario: target.section ? { section: target.section, stepId: target.stepId } : undefined,
    })
  }
  const busy = !!overlay || savingStructure || refreshingDraft
  const publicationId = saved.current_publication_id
  return (
    <StudioWorkspace
      location="builder"
      breadcrumbs={<CourseBreadcrumb items={[
        { label: "Courses", href: "/paths/" }, { label: saved.draft.title },
      ]} />}
      toolbar={
        <BuilderToolbar
          status={status}
          onPublish={confirmPublication}
          busy={busy}
          invite={mode === "account" && <Button type="button" variant="outline" aria-label="Invite students" disabled={busy}
            onClick={(event) => setOverlay({ kind: "invite", focus: event.currentTarget })}>
            <UserPlus aria-hidden="true" /><span>Invite<span className={styles.courseActionSuffix}> students</span></span>
          </Button>}
        />
      }
    >
      {problem && (
        <StudioNotification key={problem} kind="error" message={problem} action={
          <Button size="sm"
            variant="outline"
            aria-disabled={busy}
            onClick={(event) => void refreshFromNotification(event.currentTarget)}
          >
            {refreshingDraft ? "Refreshing draft…" : "Refresh draft"}
          </Button>
        } />
      )}
      {notice && <StudioNotification key={notice} message={notice} />}
      <div className={styles.courseHeading}>
        <div>
          <h1 id="builder-title" className={styles.pageTitle}>{saved.draft.title}</h1>
          {saved.draft.description && <ExpandableDescription key={saved.draft.description}
            description={saved.draft.description} lines={3} className={styles.courseDescription} />}
        </div>
        <Button type="button" variant="outline" disabled={busy} onClick={event => {
          setNotice("")
          showEditor({ kind: "details", focus: event.currentTarget })
        }}><PencilLine aria-hidden="true" />Edit course details</Button>
      </div>
      <CourseBuilder
        saved={saved}
        characters={roster}
        selectedLessonId={lessonId}
        selectedStepId={selected?.id ?? null}
        onSelect={select}
        onAttempts={publicationId ? step => router.push(`/attempts/?${new URLSearchParams({
          path: saved.path_id, step: step.id, publication: publicationId,
        })}`) : undefined}
        onEdit={(s) => edit(s.id)}
        onAdd={(lessonId) => edit(null, lessonId)}
        onSave={saveStructure}
        onRefreshDraft={async () => {
          const head = await refresh()
          setProblem("")
          return head
        }}
        busy={busy}
      />
      {history.error && <Feedback message={history.error.message} retry={history.reload} />}
      {overlay?.kind === "details" && <EditCourseDetails api={api} course={summarizeCourseDraft(saved)} returnFocus={overlay.focus}
        restored={pending?.kind === "course-details" && pending.pathId === saved.path_id ? pending.details : undefined}
        onPending={recordDetails}
        onCancel={cancel} onSaved={(head, reviewedCharacters) => {
          setSaved(head)
          if (reviewedCharacters) setRoster(reviewedCharacters)
          recordPath(head)
          cancel()
          setNotice("Course details saved.")
        }} />}
      {overlay?.kind === "invite" && (
        <InviteDialog
          read={(signal) => api.invite(saved.path_id, signal)}
          write={(action, key, signal) => api.writeInvite(saved.path_id, action, key, signal)}
          onClose={() => setOverlay(null)}
          returnFocus={overlay.focus}
        />
      )}
      {overlay?.kind === "step" && (
        <StepEditor
          api={api}
          opened={saved}
          stepId={overlay.stepId}
          lessonId={overlay.lessonId}
          initialIssue={overlay.initialIssue}
          characters={roster}
          assets={assets}
          returnFocus={overlay.focus}
          restored={overlay.restored}
          initialScenario={overlay.scenario}
          onScenarioChange={scenario => rememberStep(overlay, scenario ?? undefined)}
          onPending={record}
          onCancel={cancel}
          onSaved={(head, id) => {
            setSaved(head)
            cancel()
            select(id, true)
            setNotice("Step saved.")
            void api
              .characters()
              .then(setRoster)
              .catch(() => setProblem("Refresh the draft to reload character defaults."))
            requestAnimationFrame(() =>
              document.querySelector<HTMLElement>('#course-lessons [aria-pressed="true"]')?.focus(),
            )
          }}
        />
      )}
      {overlay?.kind === "publish" && (
        <PublishDialog
          api={api}
          opened={saved}
          onCancel={cancel}
          returnFocus={overlay.focus}
          onRefresh={refresh}
          onRepair={repair}
          onPublished={(p) => {
            setSaved((s) => ({ ...s, current_publication_id: p.publication_id }))
            cancel()
            setNotice(`Published version ${p.version_number}.`)
          }}
        />
      )}
    </StudioWorkspace>
  )
}
