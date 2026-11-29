"use client"

import { useCallback, useRef, useState } from "react"
import { useSearchParams, useRouter } from "next/navigation"
import { Button } from "@/components/ui/button"
import { StepEditor } from "@/features/steps"
import { BuilderToolbar, CourseBuilder, builderHref } from "@/features/workspace"
import { LearnerPreview, PublishDialog } from "@/features/publication"
import { StudioWorkspace } from "../studio-workspace"
import { useStudioRead, StudioError } from "@/lib/api"
import type { Assets, Character, DraftView, FieldIssue, PathDraft } from "@/lib/contracts"
import { useStudio, type StepEdits } from "../studio-session"
import { Catalogues, Feedback } from "../workspace-entry"

export function BuilderRoute() {
  const pathId = useSearchParams().get("path")
  const { api, workspace, signOut } = useStudio()
  const read = useStudioRead(pathId ? JSON.stringify([workspace.educator_id, pathId]) : null, (s) =>
    api.draft(pathId!, s),
  )
  if (!pathId || read.state !== "ready")
    return (
      <StudioWorkspace location="builder" displayName={workspace.display_name} onSignOut={signOut}>
        <Feedback
          message={!pathId ? "Choose a course." : (read.error?.message ?? "Loading saved course…")}
          back={!pathId || !!read.error}
          retry={read.error ? read.reload : undefined}
        />
      </StudioWorkspace>
    )
  return (
    <Catalogues api={api}>
      {(characters, assets) => (
        <BuilderScreen
          key={read.data.path_id}
          initial={read.data}
          characters={characters}
          assets={assets}
        />
      )}
    </Catalogues>
  )
}

type Overlay =
  | { kind: "preview" | "publish"; focus: HTMLElement | null }
  | {
      kind: "step"
      stepId: string | null
      lessonId?: string
      focus: HTMLElement | null
      restored?: StepEdits
      initialIssue?: FieldIssue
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
  const { api, workspace, signOut, pending, remember } = useStudio()
  const router = useRouter(),
    params = useSearchParams()
  const [saved, setSaved] = useState(initial)
  const [roster, setRoster] = useState(characters)
  const [overlay, setOverlay] = useState<Overlay | null>(() =>
    pending?.kind === "step" && pending.pathId === initial.path_id
      ? { kind: "step", stepId: pending.editing, focus: null, restored: pending.draft }
      : null,
  )
  const [notice, setNotice] = useState("")
  const [problem, setProblem] = useState("")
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
  const selected = saved.draft.steps.find((s) => s.id === params.get("step")) ?? saved.draft.steps[0]
  const editing = overlay?.kind === "step" ? overlay.stepId : null
  const record = useCallback(
    (draft: StepEdits | null) =>
      remember(draft ? { kind: "step", pathId: initial.path_id, editing, draft } : null),
    [remember, initial.path_id, editing],
  )
  function select(id: string, replace = false) {
    const href = builderHref(saved.path_id, id)
    if (replace) router.replace(href, { scroll: false })
    else router.push(href, { scroll: false })
  }
  function show(kind: "preview" | "publish") {
    setProblem("")
    setNotice("")
    setOverlay({ kind, focus: document.activeElement as HTMLElement })
  }
  function edit(id: string | null, lessonId?: string) {
    setProblem("")
    setNotice("")
    setOverlay({ kind: "step", stepId: id, lessonId, focus: document.activeElement as HTMLElement })
  }
  function cancel() {
    remember(null)
    setOverlay(null)
  }
  async function refresh() {
    const [head, people] = await Promise.all([api.draft(saved.path_id), api.characters()])
    setSaved(head)
    setRoster(people)
    return head
  }
  async function saveStructure(draft: PathDraft, revision: number, message: string) {
    if (structureWrite.current || revision !== saved.draft_revision) throw new StudioError(409)
    structureWrite.current = true
    setSavingStructure(true)
    setProblem("")
    setNotice("")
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
  async function repair(issues: FieldIssue[]) {
    try {
      const head = await refresh()
      const lessonIssue = issues.find(issue => /^\/draft\/lessons\/\d+$/.test(issue.path))
      if (lessonIssue) {
        const lesson = head.draft.lessons[Number(lessonIssue.path.split("/").at(-1))]
        setOverlay(null)
        setProblem(lessonIssue.message)
        requestAnimationFrame(() => document.getElementById(`add-step-${lesson?.id}`)?.focus())
        return
      }
      if (issues.some((issue) => issue.path === "/draft/steps") &&
        !head.draft.steps.some((step) => step.mode === "practice")) {
        if (head.draft.lessons.length) edit(null, head.draft.lessons[0].id)
        else {
          setOverlay(null)
          setProblem("Add a lesson and at least one practice step.")
          requestAnimationFrame(() => document.getElementById("add-lesson")?.focus())
        }
        return
      }
      const pointer = issues.map((i) => i.path.match(/^\/draft\/steps\/(\d+)/)).find(Boolean)
      const item = pointer
        ? head.draft.steps[Number(pointer[1])]
        : head.draft.steps.find((s) => s.id === selected?.id)
      if (item) {
        select(item.id, true)
        setOverlay({
          kind: "step",
          stepId: item.id,
          focus: document.activeElement as HTMLElement,
          initialIssue: issues[0],
        })
      } else setOverlay(null)
    } catch (e) {
      setOverlay(null)
      setProblem(e instanceof Error ? e.message : "Draft unavailable.")
    }
  }
  return (
    <StudioWorkspace
      location="builder"
      displayName={workspace.display_name}
      onSignOut={signOut}
      toolbar={
        <BuilderToolbar
          status={status}
          onPreview={() => show("preview")}
          onPublish={() => show("publish")}
          busy={!!overlay || savingStructure}
        />
      }
    >
      {problem && (
        <p role="alert" className="mb-3">
          {problem}{" "}
          <Button
            variant="outline"
            onClick={() => {
              void refresh()
                .then(() => setProblem(""))
                .catch(() => setProblem("Draft unavailable. Try again."))
            }}
          >
            Refresh draft
          </Button>
        </p>
      )}
      <p role="status" className="text-mint">
        {notice}
      </p>
      <CourseBuilder
        saved={saved}
        characters={roster}
        selectedStepId={selected?.id ?? null}
        onSelect={select}
        onEdit={(s) => edit(s.id)}
        onAdd={(lessonId) => edit(null, lessonId)}
        onSave={saveStructure}
        busy={!!overlay || savingStructure}
      />
      {history.error && <Feedback message={history.error.message} retry={history.reload} />}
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
      {overlay?.kind === "preview" && (
        <LearnerPreview
          api={api}
          opened={saved}
          stepId={selected?.id ?? null}
          onRepair={(issues) => void repair(issues)}
          onCancel={cancel}
          returnFocus={overlay.focus}
        />
      )}
      {overlay?.kind === "publish" && (
        <PublishDialog
          api={api}
          opened={saved}
          onCancel={cancel}
          returnFocus={overlay.focus}
          onRepair={(issues) => void repair(issues)}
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
