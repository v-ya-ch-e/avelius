"use client"

import { useEffect, useRef, useState } from "react"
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
  onRefresh,
  onRepair,
  returnFocus,
}: Actions & {
  onPublished: (p: Publication) => void
  onRefresh: (signal: AbortSignal) => Promise<DraftView>
  onRepair: (issue: FieldIssue, current: DraftView) => void
}) {
  const modal = useModalDismiss(onCancel, returnFocus)
  const request = useRef<AbortController | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [issues, setIssues] = useState<FieldIssue[] | null>(null)
  const [stale, setStale] = useState(false)
  const [reviewMessage, setReviewMessage] = useState("")
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => () => request.current?.abort(), [])

  async function publish() {
    if (request.current) return
    const controller = new AbortController()
    request.current = controller
    const { signal } = controller
    setBusy(true)
    setError("")
    setReviewMessage("")
    try {
      const head = await api.draft(opened.path_id, signal)
      signal.throwIfAborted()
      if (head.draft_revision !== opened.draft_revision) throw new StudioError(409, "stale_revision")
      if (head.checks.length) {
        setIssues(head.checks)
        return
      }
      const published = await api.publish(head.path_id, head.draft_revision, signal)
      if (!signal.aborted) onPublished(published)
    } catch (reason) {
      if (signal.aborted) return
      setError(reason instanceof Error ? reason.message : "Publication unavailable. Try again.")
      if (reason instanceof StudioError) {
        setIssues(reason.fields)
        setStale(reason.status === 409)
      }
    } finally {
      request.current = null
      if (!signal.aborted) setBusy(false)
    }
  }
  const blockers = issues ?? opened.checks
  async function review(issue?: FieldIssue) {
    if (request.current) return
    const controller = new AbortController()
    request.current = controller
    const { signal } = controller
    setBusy(true)
    setError("")
    setReviewMessage("")
    try {
      const current = await onRefresh(signal)
      signal.throwIfAborted()
      setIssues(null)
      setStale(false)
      // Issue paths contain array indices. They refer only to the draft that produced them.
      if (current.draft_revision !== opened.draft_revision) {
        setReviewMessage("The draft changed. Review the current revision before continuing.")
        heading.current?.focus()
      } else if (issue && current.checks.some(check =>
        check.path === issue.path && check.code === issue.code && check.message === issue.message)) {
        onRepair(issue, current)
      } else {
        setReviewMessage(current.checks.length ? "Review the current publication issues." : "The current draft is ready to publish.")
        heading.current?.focus()
      }
    } catch (reason) {
      if (!signal.aborted) setError(reason instanceof Error ? reason.message : "The draft could not be refreshed. Try again.")
    } finally {
      request.current = null
      if (!signal.aborted) setBusy(false)
    }
  }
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
          <AlertDialogTitle ref={heading} tabIndex={-1} className="text-2xl">Publish this course?</AlertDialogTitle>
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
        {reviewMessage && <p role="status">{reviewMessage}</p>}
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
            <Button disabled={busy} onClick={() => void review(stale ? undefined : blockers[0])}>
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
