"use client"

import { useRef, useState, type ComponentProps, type FormEvent } from "react"
import { BookPlus, UserPlus } from "lucide-react"
import { useRouter } from "next/navigation"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { WorkspacePage, builderHref } from "@/features/workspace"
import { StudioError } from "@/lib/api"
import type { PathDraft } from "@/lib/contracts"
import { useStudio } from "./studio-session"

export function StudioWorkspace({ location, toolbar, onAddCharacter, ...props }: ComponentProps<typeof WorkspacePage> & {
  location: "paths" | "builder" | "characters" | "attempts"
  onAddCharacter?: () => void
}) {
  const addAction = location === "paths" ? <CreateCourseAction /> : onAddCharacter && (
    <Button variant="outline" onClick={onAddCharacter}><UserPlus aria-hidden="true" />Add character</Button>
  )
  return <WorkspacePage {...props} toolbar={addAction ? <>{toolbar}{addAction}</> : toolbar} />
}

function CreateCourseAction() {
  const { api, recordPath } = useStudio()
  const router = useRouter()
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState("")
  const [description, setDescription] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const trigger = useRef<HTMLButtonElement>(null)
  const [submission, setSubmission] = useState<{ pathId: string; draft: PathDraft } | null>(null)
  const saving = useRef(false)

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving.current || !title.trim()) return
    saving.current = true
    setBusy(true)
    setError("")
    try {
      let candidate = submission
      if (!candidate) {
        const [pathId] = (await api.workspace()).available_path_ids
        if (!pathId) {
          setError("This credential has no unused course slot. Ask your team for a credential with another course ID.")
          return
        }
        const lesson = { id: crypto.randomUUID(), title: "General practice" }
        candidate = { pathId, draft: {
          schema_version: 2, title: title.trim(), description: description.trim(), cases: [],
          lessons: [lesson],
          steps: [{
            id: crypto.randomUUID(), mode: "exam", title: "Final patient call", topic: "Final patient call",
            lesson_id: lesson.id, task: "Begin a conversation with the assigned patient.",
            estimated_minutes: 5, case_id: null, character_id: null, character_revision: null,
            difficulty_override: null, objectives: [],
          }],
        } }
        setSubmission(candidate)
      }
      const { pathId, draft } = candidate
      const saved = await api.createPath(pathId, draft)
      recordPath(saved)
      setOpen(false)
      router.push(builderHref(saved.path_id))
    } catch (failure) {
      if (failure instanceof StudioError && failure.status >= 400 && failure.status < 500) setSubmission(null)
      setError(failure instanceof Error ? failure.message : "Could not create the course.")
    } finally {
      saving.current = false
      setBusy(false)
    }
  }

  return <>
    <Button ref={trigger} type="button" variant="outline" onClick={() => {
      setError("")
      setTitle("")
      setDescription("")
      setSubmission(null)
      setOpen(true)
    }}><BookPlus aria-hidden="true" />Add course</Button>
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
              onChange={(event) => setTitle(event.target.value)} />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="new-path-description">Description</Label>
            <Textarea id="new-path-description" maxLength={1000} value={description} disabled={busy || !!submission}
              onChange={(event) => setDescription(event.target.value)} />
          </div>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <DialogFooter>
            <Button variant="outline" type="button" disabled={busy} onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={busy || !title.trim()}>{busy ? "Creating…" : "Create draft"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  </>
}
