"use client"

import { useEffect, useRef, useState, type ComponentProps, type FormEvent } from "react"
import { BookPlus, UserPlus } from "lucide-react"
import { useRouter } from "next/navigation"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { WorkspacePage, builderHref } from "@/features/workspace"
import { StudioError, type CreateCourse } from "@/lib/api"
import { useStudio } from "./studio-session"

export function StudioWorkspace({ location, toolbar, onAddCharacter, ...props }: ComponentProps<typeof WorkspacePage> & {
  location: "paths" | "builder" | "characters" | "attempts"
  onAddCharacter?: () => void
}) {
  const addAction = location === "characters" && onAddCharacter && (
    <Button variant="outline" onClick={onAddCharacter}><UserPlus aria-hidden="true" />Add character</Button>
  )
  return <WorkspacePage {...props} toolbar={addAction ? <>{toolbar}{addAction}</> : toolbar} />
}

export function CreateCourseAction({ firstCourse = false }: { firstCourse?: boolean }) {
  const { api, recordPath } = useStudio()
  const router = useRouter()
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState("")
  const [description, setDescription] = useState("")
  const [error, setError] = useState<Error | null>(null)
  const [busy, setBusy] = useState(false)
  const trigger = useRef<HTMLButtonElement>(null)
  const [submission, setSubmission] = useState<{ key: string; input: CreateCourse } | null>(null)
  const saving = useRef<AbortController | null>(null)
  const fields = error instanceof StudioError ? error.fields : []
  const titleError = fields.find((field) => field.path === "/title")?.message
  const descriptionError = fields.find((field) => field.path === "/summary")?.message

  useEffect(() => () => saving.current?.abort(), [])

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving.current || !title.trim()) return
    const request = new AbortController()
    saving.current = request
    setBusy(true)
    setError(null)
    const candidate = submission ?? {
      key: crypto.randomUUID(),
      input: { title: title.trim(), summary: description.trim() || undefined },
    }
    setSubmission(candidate)
    try {
      const saved = await api.createCourse(candidate.input, candidate.key, request.signal)
      request.signal.throwIfAborted()
      recordPath(saved)
      setOpen(false)
      router.push(builderHref(saved.path_id))
    } catch (failure) {
      if (request.signal.aborted) return
      if (failure instanceof StudioError && (failure.status === 422 || failure.status === 409)) setSubmission(null)
      setError(failure instanceof Error ? failure : new Error("Could not create the course. Try again."))
    } finally {
      saving.current = null
      if (!request.signal.aborted) setBusy(false)
    }
  }

  return <>
    <Button ref={trigger} type="button" variant={firstCourse ? "default" : "outline"} onClick={() => {
      if (!submission) {
        setError(null)
        setTitle("")
        setDescription("")
      }
      setOpen(true)
    }}><BookPlus aria-hidden="true" />{firstCourse ? "Create your first course" : "Add course"}</Button>
    <Dialog open={open} onOpenChange={(next) => { if (!saving.current) setOpen(next) }}>
      <DialogContent showCloseButton={!busy} onCloseAutoFocus={(event) => {
        if (trigger.current?.isConnected) { event.preventDefault(); trigger.current.focus() }
      }}>
        <DialogHeader>
          <DialogTitle>Create course</DialogTitle>
          <DialogDescription>Start with one lesson and a final exam. Add lessons and practice steps in the builder.</DialogDescription>
        </DialogHeader>
        <form className="grid gap-4" onSubmit={(event) => void create(event)}>
          <div className="grid gap-2">
            <Label htmlFor="new-path-title">Course title</Label>
            <Input id="new-path-title" required maxLength={160} value={title} disabled={busy || !!submission}
              aria-invalid={!!titleError} aria-describedby={titleError ? "new-path-title-error" : undefined}
              onChange={(event) => setTitle(event.target.value)} />
            {titleError && <p id="new-path-title-error" role="alert" className="text-sm text-destructive">{titleError}</p>}
          </div>
          <div className="grid gap-2">
            <Label htmlFor="new-path-description">Description (optional)</Label>
            <Textarea id="new-path-description" maxLength={1000} value={description} disabled={busy || !!submission}
              aria-invalid={!!descriptionError} aria-describedby={descriptionError ? "new-path-description-error" : undefined}
              onChange={(event) => setDescription(event.target.value)} />
            {descriptionError && <p id="new-path-description-error" role="alert" className="text-sm text-destructive">{descriptionError}</p>}
          </div>
          {error && !titleError && !descriptionError && <p role="alert" className="text-sm text-destructive">{error.message}</p>}
          <DialogFooter>
            <Button variant="outline" type="button" disabled={busy} onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={busy || !title.trim()}>{busy ? "Creating…" : "Create draft"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  </>
}
