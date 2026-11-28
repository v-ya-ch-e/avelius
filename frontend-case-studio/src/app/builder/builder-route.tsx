"use client"

import { useCallback, useState } from "react"
import { useSearchParams, useRouter } from "next/navigation"
import { Button } from "@/components/ui/button"
import { StepEditor } from "@/features/steps"
import { BuilderToolbar, PathBuilder, WorkspaceShell, builderHref } from "@/features/workspace"
import { LearnerPreview, PublishDialog } from "@/features/publication"
import { useStudioRead, StudioError } from "@/lib/api"
import type { Assets, Character, DraftView, FieldIssue } from "@/lib/contracts"
import { useStudio, type LessonEdits } from "../studio-session"
import { Catalogues, Feedback } from "../workspace-entry"

export function BuilderRoute() {
  const pathId = useSearchParams().get("path")
  const { api, workspace, signOut } = useStudio()
  const read = useStudioRead(pathId ? JSON.stringify([workspace.educator_id, pathId]) : null, (s) =>
    api.draft(pathId!, s),
  )
  if (!pathId || read.state !== "ready")
    return (
      <WorkspaceShell location="builder" displayName={workspace.display_name} onSignOut={signOut}>
        <Feedback
          message={!pathId ? "Choose a learning path." : (read.error?.message ?? "Loading saved path…")}
          back={!pathId || !!read.error}
          retry={read.error ? read.reload : undefined}
        />
      </WorkspaceShell>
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
      focus: HTMLElement | null
      restored?: LessonEdits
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
    (draft: LessonEdits | null) =>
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
  function edit(id: string | null) {
    setProblem("")
    setNotice("")
    setOverlay({ kind: "step", stepId: id, focus: document.activeElement as HTMLElement })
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
  async function repair(issues: FieldIssue[]) {
    try {
      const head = await refresh()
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
    <WorkspaceShell
      location="builder"
      displayName={workspace.display_name}
      pathId={saved.path_id}
      pathTitle={saved.draft.title}
      onSignOut={signOut}
      toolbar={
        <BuilderToolbar
          status={status}
          onPreview={() => show("preview")}
          onPublish={() => show("publish")}
          busy={!!overlay}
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
      {overlay?.kind !== "preview" && (
        <PathBuilder
          saved={saved}
          characters={roster}
          selectedStepId={selected?.id ?? null}
          onSelect={select}
          onEdit={(s) => edit(s.id)}
          onAdd={() => edit(null)}
          onReorder={async (order, revision) => {
            if (revision !== saved.draft_revision) throw new StudioError(409)
            const steps = order.map((id) => saved.draft.steps.find((s) => s.id === id)!)
            try {
              setSaved(await api.saveDraft(saved, { ...saved.draft, steps }))
              setNotice("Step moved.")
            } catch (e) {
              setProblem(e instanceof Error ? e.message : "Could not save the new order.")
              throw e
            }
          }}
          onAttempts={
            saved.current_publication_id
              ? (s) =>
                  router.push(
                    `/attempts/?${new URLSearchParams({ path: saved.path_id, step: s.id, publication: saved.current_publication_id! })}`,
                  )
              : undefined
          }
        />
      )}
      {history.error && <Feedback message={history.error.message} retry={history.reload} />}
      {overlay?.kind === "step" && (
        <StepEditor
          api={api}
          opened={saved}
          stepId={overlay.stepId}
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
            setNotice("Lesson saved.")
            void api
              .characters()
              .then(setRoster)
              .catch(() => setProblem("Refresh the draft to reload character defaults."))
            requestAnimationFrame(() =>
              document.querySelector<HTMLElement>('#path-step-list [aria-pressed="true"]')?.focus(),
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
    </WorkspaceShell>
  )
}
