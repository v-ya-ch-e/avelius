"use client"

import { useEffect, useId, useRef, useState } from "react"
import { EditorSheet } from "@/components/editor-sheet"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { StudioError, useStudioRead, type StudioApi } from "@/lib/api"
import type { DraftView, PathSummary } from "@/lib/contracts"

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

export function EditCourseDetails({ api, course, onSaved, onCancel, returnFocus }: {
  api: StudioApi
  course: PathSummary
  onSaved: (draft: DraftView) => void
  onCancel: () => void
  returnFocus: HTMLElement | null
}) {
  const read = useStudioRead(course.path_id, signal => api.draft(course.path_id, signal))
  const [titleEdit, setTitleEdit] = useState<string>()
  const [descriptionEdit, setDescriptionEdit] = useState<string>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<StudioError>()
  const [staleRevision, setStaleRevision] = useState<number>()
  const saving = useRef<AbortController | null>(null)
  const opened = read.data
  const baseTitle = opened?.draft.title ?? course.title
  const baseDescription = opened?.draft.description ?? course.description
  const title = titleEdit ?? baseTitle
  const description = descriptionEdit ?? baseDescription
  const dirty = titleEdit !== undefined || descriptionEdit !== undefined
  const changed = title.trim() !== baseTitle || description.trim() !== baseDescription
  const stale = staleRevision !== undefined && staleRevision === opened?.draft_revision
  const saveDisabled = !opened || stale || !changed || !title.trim()
  const titleError = error?.fields.find(field => field.path === "/draft/title")?.message
  const descriptionError = error?.fields.find(field => field.path === "/draft/description")?.message

  useEffect(() => () => saving.current?.abort(), [])

  async function save() {
    if (!opened || saveDisabled || saving.current) return
    const request = new AbortController()
    saving.current = request
    setBusy(true)
    setError(undefined)
    try {
      const saved = await api.saveDraft(opened, {
        ...opened.draft, title: title.trim(), description: description.trim(),
      }, request.signal)
      if (!request.signal.aborted) onSaved(saved)
    } catch (failure) {
      if (request.signal.aborted) return
      const problem = failure instanceof StudioError ? failure : new StudioError(503)
      if (problem.status === 409) setStaleRevision(opened.draft_revision)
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
      {stale && <div className="grid justify-items-start gap-2">
        <p role="alert" className="text-sm text-destructive">The draft has changed. Review the latest details before saving.</p>
        <Button type="button" variant="outline" size="sm" onClick={() => { setError(undefined); read.reload() }}>
          Review latest draft
        </Button>
      </div>}
      {staleRevision !== undefined && opened && !stale && <div className="grid gap-1 rounded-lg bg-secondary p-3 text-sm wrap-anywhere">
        <p role="status" className="font-medium">Latest saved details</p>
        <p>{baseTitle}</p>
        {baseDescription && <p className="whitespace-pre-wrap text-muted-foreground">{baseDescription}</p>}
      </div>}
      <CourseDetailsFields title={title} description={description} disabled={busy || !opened}
        titleError={titleError} descriptionError={descriptionError}
        onTitle={value => { setTitleEdit(value === baseTitle ? undefined : value); setError(undefined) }}
        onDescription={value => { setDescriptionEdit(value === baseDescription ? undefined : value); setError(undefined) }} />
      {error && error.status !== 409 && !titleError && !descriptionError && <p role="alert" className="text-sm text-destructive">{error.message}</p>}
      <p className="text-sm text-muted-foreground">Publish the course to share these details with learners.</p>
    </div>
  </EditorSheet>
}
