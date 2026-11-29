"use client"

import { useRef, useState } from "react"
import { Button } from "@/components/ui/button"
import { useModalDismiss } from "@/components/ui/dialog"
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { StudioError, type StudioApi } from "@/lib/api"
import type { DraftView, FieldIssue, Publication } from "@/lib/contracts"

type Actions = { api: StudioApi; opened: DraftView; onCancel: () => void; returnFocus?: HTMLElement | null }
export function PublishDialog({
  api,
  opened,
  onCancel,
  onPublished,
  onRepair,
  returnFocus,
}: Actions & {
  onPublished: (p: Publication) => void
  onRepair: (issues: FieldIssue[]) => void
}) {
  const modal = useModalDismiss(onCancel, returnFocus)
  const locked = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [issues, setIssues] = useState<FieldIssue[]>([])
  const [stale, setStale] = useState(false)
  async function publish() {
    if (locked.current) return
    locked.current = true
    setBusy(true)
    setError("")
    try {
      const head = await api.draft(opened.path_id)
      if (head.draft_revision !== opened.draft_revision) throw new StudioError(409, "stale_revision")
      if (head.checks.length) {
        setIssues(head.checks)
        return
      }
      onPublished(await api.publish(head.path_id, head.draft_revision))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Publication unavailable. Try again.")
      if (reason instanceof StudioError) {
        setIssues(reason.fields)
        setStale(reason.status === 409)
      }
    } finally {
      locked.current = false
      setBusy(false)
    }
  }
  const blockers = issues.length ? issues : opened.checks
  return (
    <AlertDialog
      open={modal.open}
      onOpenChange={(next) => {
        if (!next && !busy) modal.dismiss()
      }}
    >
      <AlertDialogContent
        className="max-w-[486px] bg-secondary"
        onCloseAutoFocus={modal.onCloseAutoFocus}
      >
        <AlertDialogHeader>
          <AlertDialogTitle className="text-2xl">Publish this course?</AlertDialogTitle>
          <AlertDialogDescription>
            Learners will see these lessons, their steps and the character assignments. Exam criteria are revealed
            after the call.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <p className="text-sm text-muted-foreground">
          Saved revision {opened.draft_revision}
          {opened.current_publication_id ? " · A previous version is live" : ""}
        </p>
        {error && <p role="alert">{error}</p>}
        {blockers.length > 0 && (
          <ul aria-label="Publication issues">
            {blockers.map((f, i) => (
              <li key={i}>{f.message}</li>
            ))}
          </ul>
        )}
        <AlertDialogFooter>
          <Button variant="outline" disabled={busy} onClick={modal.dismiss}>
            Cancel
          </Button>
          {stale || blockers.length ? (
            <Button onClick={() => onRepair(blockers)}>
              {stale ? "Review current draft" : "Review issues"}
            </Button>
          ) : (
            <Button disabled={busy} onClick={publish}>
              {busy ? "Publishing…" : "Publish course"}
            </Button>
          )}
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
