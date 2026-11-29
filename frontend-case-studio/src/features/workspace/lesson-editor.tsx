"use client"

import { useRef, useState, type FormEvent } from "react"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { changedAssignments } from "@/features/steps/model"
import { StudioError } from "@/lib/api"
import { lessonDescriptionLimit, type Character, type DraftView, type PathDraft } from "@/lib/contracts"
import { CharacterRevisionReview, characterRevisionsChanged } from "./character-revision-review"
import { applyLessonEdits, type LessonEdits } from "./lesson-edit"

type Props = {
  opened: DraftView
  lessonId?: string
  characters: Character[]
  onSave: (draft: PathDraft, expectedRevision: number, notice: string) => Promise<void>
  onRefreshDraft: () => Promise<DraftView>
  onClose: () => void
}

export function LessonEditor({ opened, lessonId, characters, onSave, onRefreshDraft, onClose }: Props) {
  const [id] = useState(() => lessonId ?? crypto.randomUUID())
  const [base, setBase] = useState(opened)
  const [edits, setEdits] = useState<LessonEdits>({})
  const [open, setOpen] = useState(true)
  const [operation, setOperation] = useState<"save" | "refresh" | null>(null)
  const [error, setError] = useState("")
  const [needsRefresh, setNeedsRefresh] = useState(false)
  const [reviewed, setReviewed] = useState(false)
  const [characterConflict, setCharacterConflict] = useState(false)
  const [acceptedDraft, setAcceptedDraft] = useState<PathDraft | null>(null)
  const active = useRef(false)
  const titleInput = useRef<HTMLInputElement>(null)
  const lesson = base.draft.lessons.find(row => row.id === id)
  const original = opened.draft.lessons.find(row => row.id === id)
  const removed = Boolean(original && !lesson)
  const values = lesson ?? original
  const title = edits.title ?? values?.title ?? ""
  const description = edits.description ?? values?.description ?? ""
  const descriptionLength = [...description.trim()].length
  const descriptionTooLong = descriptionLength > lessonDescriptionLimit
  const draft = acceptedDraft ?? base.draft
  const reviewCharacters = reviewed && !acceptedDraft && changedAssignments(base.draft, characters).length > 0
  const unavailableCharacters = reviewed && characterConflict && !acceptedDraft && !reviewCharacters
  const full = !lesson && draft.lessons.length >= 32
  const saveDisabled = Boolean(operation || needsRefresh || reviewCharacters || unavailableCharacters || removed || full || !title.trim() || descriptionTooLong)

  async function refresh() {
    if (active.current) return
    active.current = true
    setOperation("refresh")
    setError("")
    try {
      const latest = await onRefreshDraft()
      setBase(latest)
      setAcceptedDraft(null)
      setReviewed(true)
      setNeedsRefresh(false)
      setCharacterConflict(latest.checks.some(issue => /^\/draft\/steps\/\d+\/character_revision$/.test(issue.path)))
      requestAnimationFrame(() => titleInput.current?.focus())
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not refresh the draft. Try again.")
    } finally {
      active.current = false
      setOperation(null)
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saveDisabled || active.current) return
    active.current = true
    setOperation("save")
    setError("")
    try {
      await onSave(applyLessonEdits(draft, id, edits), base.draft_revision, lesson ? "Lesson saved." : "Lesson added.")
      setOpen(false)
    } catch (failure) {
      if (failure instanceof StudioError && failure.status === 409) {
        setNeedsRefresh(true)
        setError(characterRevisionsChanged(failure)
          ? "An assigned character changed. Review the latest draft to continue."
          : "The draft has changed. Review the latest draft before saving.")
      } else {
        setError(failure instanceof Error ? failure.message : "Could not save the lesson.")
      }
    } finally {
      active.current = false
      setOperation(null)
    }
  }

  return <Dialog open={open} onOpenChange={next => { if (!active.current) setOpen(next) }}>
    <DialogContent className="min-[711px]:max-h-[calc(100dvh-1rem)] min-[711px]:overflow-y-auto"
      showCloseButton={!operation} onCloseAutoFocus={event => {
        event.preventDefault()
        onClose()
        requestAnimationFrame(() => {
          const trigger = lessonId && document.getElementById(`manage-lesson-${lessonId}`)
          const returnFocus = trigger || document.getElementById("add-lesson")
          returnFocus?.focus()
        })
      }}>
      <DialogHeader>
        <DialogTitle>{lessonId ? "Edit lesson" : "Add lesson"}</DialogTitle>
        <DialogDescription>The title and description appear in the published course.</DialogDescription>
      </DialogHeader>
      <form className="grid gap-4" onSubmit={event => void save(event)}>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        {(needsRefresh || unavailableCharacters) && <div className="grid justify-items-start gap-2">
          {unavailableCharacters && <p role="alert" className="text-sm text-destructive">The current character assignment is unavailable. Review the latest draft to try again.</p>}
          <Button type="button" variant="outline" size="sm" disabled={!!operation} onClick={() => void refresh()}>
            {operation === "refresh" ? "Refreshing draft…" : "Review latest draft"}
          </Button>
        </div>}
        {removed && <p role="alert" className="text-sm text-destructive">This lesson was removed from the latest draft. You can copy your entries before closing.</p>}
        {full && !removed && <p role="alert" className="text-sm text-destructive">The latest draft already has 32 lessons.</p>}
        {reviewed && lesson && !needsRefresh && <div className="grid gap-1 rounded-lg bg-secondary p-3 text-sm wrap-anywhere">
          <p className="font-medium">Latest saved lesson</p>
          <p>{lesson.title}</p>
          {lesson.description && <p className="whitespace-pre-wrap text-muted-foreground">{lesson.description}</p>}
        </div>}
        {reviewCharacters && !needsRefresh && !removed && <CharacterRevisionReview draft={base.draft}
          characters={characters} onAccept={setAcceptedDraft} />}
        <div className="grid gap-2">
          <Label htmlFor="lesson-title">Lesson title</Label>
          <Input id="lesson-title" ref={titleInput} required maxLength={160} disabled={!!operation} value={title}
            onChange={event => {
              const value = event.target.value
              setEdits(previous => ({ ...previous, title: value === (values?.title ?? "") ? undefined : value }))
            }} />
        </div>
        <div className="grid gap-2">
          <Label htmlFor="lesson-description">Lesson description</Label>
          <Textarea id="lesson-description" rows={4} disabled={!!operation} aria-invalid={descriptionTooLong}
            aria-describedby="lesson-description-help lesson-description-length" value={description}
            onChange={event => {
              const value = event.target.value
              setEdits(previous => ({ ...previous, description: value === (values?.description ?? "") ? undefined : value }))
            }} />
          <p id="lesson-description-help" className="text-sm text-muted-foreground">
            Briefly explain why the lesson matters, what students will learn, and what they should already know.
          </p>
          <p id="lesson-description-length" className={descriptionTooLong ? "text-sm text-destructive" : "text-sm text-muted-foreground"}>
            {descriptionLength} / {lessonDescriptionLimit} characters
          </p>
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" disabled={!!operation} onClick={() => setOpen(false)}>Cancel</Button>
          <Button type="submit" disabled={saveDisabled}>{operation === "save" ? "Saving…" : "Save lesson"}</Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
}
