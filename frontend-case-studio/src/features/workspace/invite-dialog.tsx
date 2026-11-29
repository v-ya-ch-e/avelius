"use client"

import { useEffect, useRef, useState } from "react"
import { Copy, RefreshCw } from "lucide-react"
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, useModalDismiss } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { StudioError, useStudioRead, type CourseInvite } from "@/lib/api"

function invitationLink(code: string) {
  const origin = window.location.protocol === "https:" ? window.location.origin : "https://doubleu.team"
  const link = new URL("/join", origin)
  link.hash = new URLSearchParams({ code }).toString()
  return link.href
}

export function InviteDialog({ read, write, onClose, returnFocus }: {
  read: (signal: AbortSignal) => Promise<CourseInvite>
  write: (action: "create" | "replace", idempotencyKey: string, signal: AbortSignal) => Promise<CourseInvite>
  onClose: () => void
  returnFocus: HTMLElement | null
}) {
  const modal = useModalDismiss(onClose, returnFocus)
  const [createKey] = useState(() => crypto.randomUUID())
  const invite = useStudioRead(createKey, async (signal) => {
    const existing = await read(signal)
    if (existing.code) return existing
    signal.throwIfAborted()
    const created = await write("create", createKey, signal)
    if (!created.code) throw new Error("The invitation is missing a code")
    return created
  })
  const [replacement, setReplacement] = useState<CourseInvite | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [replacing, setReplacing] = useState(false)
  const pending = useRef<AbortController | null>(null)
  const replaceKey = useRef<string | null>(null)
  const [replaceError, setReplaceError] = useState("")
  const [copyStatus, setCopyStatus] = useState("")
  const linkField = useRef<HTMLInputElement>(null)
  const value = replacement ?? invite.data
  const link = value?.code ? invitationLink(value.code) : undefined

  useEffect(() => () => pending.current?.abort(), [])

  async function copy() {
    if (!link) return
    try {
      await navigator.clipboard.writeText(link)
      setCopyStatus("Invitation link copied.")
    } catch {
      linkField.current?.focus()
      linkField.current?.select()
      setCopyStatus("Copy the selected link using your keyboard or device menu.")
    }
  }

  async function replace() {
    if (pending.current) return
    const request = new AbortController()
    pending.current = request
    setReplacing(true)
    setReplaceError("")
    replaceKey.current ??= crypto.randomUUID()
    try {
      const result = await write("replace", replaceKey.current, request.signal)
      request.signal.throwIfAborted()
      if (!result.code) throw new Error("The invitation is missing a code")
      setReplacement(result)
      setCopyStatus("Invitation link replaced.")
      replaceKey.current = null
      setConfirming(false)
    } catch (error) {
      if (request.signal.aborted) return
      setReplaceError(error instanceof StudioError && error.status === 409
        ? "The invitation changed. Cancel to reload the current link."
        : error instanceof Error ? error.message : "Could not replace the link. Try again.")
    } finally {
      pending.current = null
      if (!request.signal.aborted) setReplacing(false)
    }
  }

  function confirm(open: boolean) {
    if (pending.current) return
    setConfirming(open)
    if (!open && replaceKey.current) {
      replaceKey.current = null
      setReplaceError("")
      setCopyStatus("")
      setReplacement(null)
      invite.reload()
    }
  }

  return <Dialog open={modal.open} onOpenChange={(open) => { if (!open && !pending.current) modal.dismiss() }}>
    <DialogContent onCloseAutoFocus={modal.onCloseAutoFocus}>
      <DialogHeader>
        <DialogTitle>Invite students</DialogTitle>
        <DialogDescription>Share one link with your students so they can join this course.</DialogDescription>
      </DialogHeader>
      {link ? <>
        {!value?.publication_id && <p className="rounded-lg border bg-accent p-3 text-sm">
          Students can join now and start practicing after you publish the course.
        </p>}
        <div className="grid gap-2">
          <Label htmlFor="course-invite-link">Invitation link</Label>
          <div className="flex flex-wrap gap-2">
            <Input ref={linkField} id="course-invite-link" readOnly value={link} className="min-w-0 flex-[1_1_12rem]" />
            <Button type="button" onClick={() => void copy()}><Copy aria-hidden="true" />Copy link</Button>
          </div>
          <p role="status" className="text-sm text-muted-foreground">{copyStatus}</p>
        </div>
        <DialogFooter>
          <Button type="button" variant="ghost" onClick={modal.dismiss}>Done</Button>
          <AlertDialog open={confirming} onOpenChange={confirm}>
            <AlertDialogTrigger asChild>
              <Button type="button" variant="outline"><RefreshCw aria-hidden="true" />Replace link</Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Replace invitation link?</AlertDialogTitle>
                <AlertDialogDescription>
                  The current link will stop admitting students. Students who have already joined will keep their access.
                </AlertDialogDescription>
              </AlertDialogHeader>
              {replaceError && <p role="alert" className="text-sm text-destructive">{replaceError}</p>}
              <AlertDialogFooter>
                <AlertDialogCancel disabled={replacing}>Cancel</AlertDialogCancel>
                <AlertDialogAction disabled={replacing} onClick={(event) => {
                  event.preventDefault()
                  void replace()
                }}>{replacing ? "Replacing…" : "Replace link"}</AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </DialogFooter>
      </> : invite.error ? <div className="grid justify-items-start gap-3">
        <p role="alert" className="text-sm text-destructive">{invite.error.message}</p>
        <Button type="button" variant="outline" onClick={invite.reload}>Retry</Button>
      </div> : <p role="status" className="text-sm text-muted-foreground">Preparing invitation link…</p>}
    </DialogContent>
  </Dialog>
}
