"use client"

import { useEffect, useId, useRef, useState } from "react"
import { EditorSheet } from "@/components/editor-sheet"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { changedAssignments } from "@/features/steps/model"
import { StudioError, useStudioRead, type StudioApi } from "@/lib/api"
import type { Character, DraftView, PathDraft, PathSummary } from "@/lib/contracts"
import { CharacterRevisionReview, characterRevisionsChanged } from "./character-revision-review"

type DetailFields = Pick<PathDraft, "title" | "description">
export type CourseDetailsEdits = { baseRevision: number; fields: Partial<DetailFields> }

export function CourseDetailsFields({ title, description, disabled, titleError, descriptionError, onTitle, onDescription }: {
  title: string
  description: string
  disabled?: boolean
  titleError?: string
  descriptionError?: string
  onTitle: (value: string) => void
  onDescription: (value: string) => void
}) {
  const titleId = useId()
  const descriptionId = useId()
  return <>
    <div className="grid gap-2">
      <Label htmlFor={titleId}>Course title</Label>
      <Input id={titleId} required maxLength={160} value={title} disabled={disabled}
        aria-invalid={!!titleError} aria-describedby={titleError ? `${titleId}-error` : undefined}
        onChange={event => onTitle(event.target.value)} />
      {titleError && <p id={`${titleId}-error`} role="alert" className="text-sm text-destructive">{titleError}</p>}
    </div>
    <div className="grid gap-2">
      <Label htmlFor={descriptionId}>Description (optional)</Label>
      <Textarea id={descriptionId} maxLength={1000} value={description} disabled={disabled}
        aria-invalid={!!descriptionError} aria-describedby={descriptionError ? `${descriptionId}-error` : undefined}
        onChange={event => onDescription(event.target.value)} />
      {descriptionError && <p id={`${descriptionId}-error`} role="alert" className="text-sm text-destructive">{descriptionError}</p>}
    </div>
  </>
}

export function EditCourseDetails({ api, course, onSaved, onCancel, returnFocus, restored, onPending }: {
  api: StudioApi
  course: PathSummary
  onSaved: (draft: DraftView, characters?: Character[]) => void
  onCancel: () => void
  returnFocus: HTMLElement | null
  restored?: CourseDetailsEdits
  onPending?: (edits: CourseDetailsEdits | null) => void
}) {
  const [edits, setEdits] = useState<Partial<DetailFields>>(() => restored?.fields ?? {})
  const [restoredRevision] = useState(restored?.baseRevision)
  const [refresh, setRefresh] = useState({ number: 0, characters: false })
  const read = useStudioRead(JSON.stringify([course.path_id, refresh.number]), async signal => {
    const [head, characters] = await Promise.all([
      api.draft(course.path_id, signal), refresh.characters ? api.characters(signal) : undefined,
    ])
    return { head, characters }
  })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<StudioError>()
  const [conflict, setConflict] = useState<{ readNumber: number; characters: boolean }>()
  const [accepted, setAccepted] = useState<{ readNumber: number; draft: PathDraft }>()
  const saving = useRef<AbortController | null>(null)
  const opened = read.data?.head
  const characters = read.data?.characters
  const baseTitle = opened?.draft.title ?? course.title
  const baseDescription = opened?.draft.description ?? course.description
  const title = edits.title ?? baseTitle
  const description = edits.description ?? baseDescription
  const dirty = title !== baseTitle || description !== baseDescription
  const nextTitle = edits.title?.trim() ?? baseTitle
  const nextDescription = edits.description?.trim() ?? baseDescription
  const changed = nextTitle !== baseTitle || nextDescription !== baseDescription
  const needsRefresh = conflict?.readNumber === refresh.number
  const approvedDraft = accepted?.readNumber === refresh.number ? accepted.draft : undefined
  const needsApproval = !needsRefresh && !approvedDraft && opened && characters && changedAssignments(opened.draft, characters).length > 0
  const saveDisabled = !opened || needsRefresh || Boolean(needsApproval) || !changed || !nextTitle
  const showLatest = opened && !needsRefresh && (refresh.number > 0 ||
    (restoredRevision !== undefined && restoredRevision !== opened.draft_revision))
  const titleError = error?.fields.find(field => field.path === "/draft/title")?.message
  const descriptionError = error?.fields.find(field => field.path === "/draft/description")?.message

  useEffect(() => () => saving.current?.abort(), [])

  function edit<K extends keyof DetailFields>(key: K, value: DetailFields[K], base: DetailFields[K]) {
    if (!opened) return
    const fields = { ...edits }
    if (value === base) delete fields[key]
    else fields[key] = value
    setEdits(fields)
    setError(undefined)
    onPending?.(Object.keys(fields).length ? { baseRevision: opened.draft_revision, fields } : null)
  }

  async function save() {
    if (!opened || saveDisabled || saving.current) return
    const request = new AbortController()
    saving.current = request
    setBusy(true)
    setError(undefined)
    try {
      const saved = await api.saveDraft(opened, {
        ...(approvedDraft ?? opened.draft), title: nextTitle, description: nextDescription,
      }, request.signal)
      if (!request.signal.aborted) onSaved(saved, characters)
    } catch (failure) {
      if (request.signal.aborted) return
      const problem = failure instanceof StudioError ? failure : new StudioError(503)
      if (problem.status === 409) setConflict({ readNumber: refresh.number, characters: characterRevisionsChanged(problem) })
      setError(problem)
    } finally {
      saving.current = null
      if (!request.signal.aborted) setBusy(false)
    }
  }

  return <EditorSheet title="Edit course details" saveLabel="Save details" dirty={dirty} busy={busy}
    saveDisabled={saveDisabled} onSave={() => void save()} onCancel={onCancel} returnFocus={returnFocus}>
    <div className="grid gap-5">
      {read.state === "loading" && <p role="status" className="text-sm text-muted-foreground">Loading the latest draft…</p>}
      {read.state === "error" && <div className="grid justify-items-start gap-2">
        <p role="alert" className="text-sm text-destructive">{read.error.message}</p>
        <Button type="button" variant="outline" size="sm" onClick={read.reload}>Retry</Button>
      </div>}
      {needsRefresh && <div className="grid justify-items-start gap-2">
        <p role="alert" className="text-sm text-destructive">{conflict.characters
          ? "A referenced character has changed. Review the current assignments before saving."
          : "The draft has changed. Review the latest details before saving."}</p>
        <Button type="button" variant="outline" size="sm" onClick={() => {
          setError(undefined)
          setRefresh({ number: refresh.number + 1, characters: conflict.characters })
        }}>
          {conflict.characters ? "Review character updates" : "Review latest draft"}
        </Button>
      </div>}
      {showLatest && <div className="grid gap-1 rounded-lg bg-secondary p-3 text-sm wrap-anywhere">
        <p role="status" className="font-medium">Latest saved details</p>
        <p>{baseTitle}</p>
        {baseDescription && <p className="whitespace-pre-wrap text-muted-foreground">{baseDescription}</p>}
      </div>}
      {needsApproval && <CharacterRevisionReview draft={opened.draft} characters={characters}
        onAccept={draft => setAccepted({ readNumber: refresh.number, draft })} />}
      {opened && <CourseDetailsFields title={title} description={description} disabled={busy}
        titleError={titleError} descriptionError={descriptionError}
        onTitle={value => edit("title", value, baseTitle)}
        onDescription={value => edit("description", value, baseDescription)} />}
      {error && error.status !== 409 && !titleError && !descriptionError && <p role="alert" className="text-sm text-destructive">{error.message}</p>}
      <p className="text-sm text-muted-foreground">Publish the course to share these details with learners.</p>
    </div>
  </EditorSheet>
}
