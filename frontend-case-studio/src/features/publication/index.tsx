"use client"

import Image from "next/image"
import { useRef, useState } from "react"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, useModalDismiss } from "@/components/ui/dialog"
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Portrait } from "@/features/characters"
import { StudioError, useStudioRead, type StudioApi } from "@/lib/api"
import type { DraftView, FieldIssue, PublicPath, Publication } from "@/lib/contracts"
import styles from "./publication.module.css"

function PhoneStatus() {
  return (
    <div className={styles.phoneStatus} aria-hidden="true">
      <span>9:41</span>
      <i />
      <span>▴ ▰</span>
    </div>
  )
}
export function LearnerProjection({ projection, stepId }: { projection: PublicPath; stepId: string | null }) {
  const initial = Math.max(
    0,
    projection.steps.findIndex((s) => s.step_id === stepId),
  )
  const [id, select] = useState(stepId)
  const [pane, showPane] = useState<"path" | "brief">("path")
  const briefSwitch = useRef<HTMLButtonElement>(null)
  const brief = projection.steps.find((s) => s.step_id === id) ?? projection.steps[0]
  if (!brief) return <p>This saved course has no steps.</p>
  const lessonIndex = projection.lessons.findIndex(lesson => lesson.step_ids.includes(brief.step_id))
  const lesson = projection.lessons[lessonIndex]
  if (!lesson) return <p>The course lessons are unavailable.</p>
  const previousLesson = projection.lessons[lessonIndex - 1]
  const nextLesson = projection.lessons[lessonIndex + 1]
  return (
    <div className={styles.phones} data-active-pane={pane}>
      <div className={styles.paneSwitcher} role="group" aria-label="Preview view">
        <Button size="sm" variant={pane === "path" ? "secondary" : "ghost"} aria-pressed={pane === "path"}
          onClick={() => showPane("path")}>Course</Button>
        <Button ref={briefSwitch} size="sm" variant={pane === "brief" ? "secondary" : "ghost"} aria-pressed={pane === "brief"}
          onClick={() => showPane("brief")}>Case brief</Button>
      </div>
      <section data-pane="path">
        <h3>Course</h3>
        <div className={styles.phone}>
          <PhoneStatus />
          <div className={styles.phoneBrand}>
            <Image src="/design/preview-wordmark.svg" alt="Avelios" width={96} height={27} data-studio-wordmark />
            <small>Example progress</small>
          </div>
          <p className={styles.pathName}>{projection.title}</p>
          <p className={styles.sectionName}>{lessonIndex + 1}. {lesson.title}</p>
          <ol className={styles.milestones}>
            {projection.steps.map((s, i) => lesson.step_ids.includes(s.step_id) && (
              <li key={s.step_id}>
                <button
                  type="button"
                  aria-pressed={s.step_id === brief.step_id}
                  onClick={() => {
                    select(s.step_id)
                    showPane("brief")
                    if (briefSwitch.current?.offsetParent) briefSwitch.current.focus()
                  }}
                >
                  <Portrait name={s.patient_name} portraitKey={s.portrait_key} size={44} />
                  <span>
                    <small>
                      {s.mode === "exam"
                        ? "Exam"
                        : i < initial
                          ? "Completed"
                          : i === initial
                            ? "Up next"
                            : "Upcoming"}
                    </small>
                    <strong>{s.title}</strong>
                    <span>{s.patient_name}</span>
                  </span>
                </button>
              </li>
            ))}
          </ol>
          <div className="flex flex-wrap justify-between gap-2 px-3 pb-3" role="group" aria-label="Preview lessons">
            <Button size="sm" variant="outline" disabled={!previousLesson}
              onClick={() => select(previousLesson.step_ids[0])}>Previous lesson</Button>
            <Button size="sm" variant="outline" disabled={!nextLesson}
              onClick={() => select(nextLesson.step_ids[0])}>Next lesson</Button>
          </div>
          <i className={styles.home} />
        </div>
      </section>
      <section data-pane="brief">
        <h3>Case brief</h3>
        <div className={styles.phone}>
          <PhoneStatus />
          <div aria-live="polite">
            <div key={brief.step_id} className={styles.brief} data-studio-enter>
              <h4>{brief.mode === "exam" ? "Exam call" : "Before the call"}</h4>
              <div className={styles.identity}>
                <small>
                  {brief.mode === "exam" ? "Exam" : "Practice"} · {brief.estimated_minutes} min
                </small>
                <h5>{brief.title}</h5>
                {brief.topic && brief.topic !== brief.title && <small>{brief.topic}</small>}
                <div className={styles.patient}>
                  <Portrait name={brief.patient_name} portraitKey={brief.portrait_key} size={36} />
                  <div>
                    {brief.patient_name}
                    <small>Simulated patient</small>
                  </div>
                </div>
                {brief.mode === "practice" && <p>{brief.situation}</p>}
              </div>
              <div className={styles.focus}>
                <strong>{brief.mode === "practice" ? "Your objectives" : "Your task"}</strong>
                <p>{brief.mode === "exam" ? "Introduce yourself and let the patient tell you what brought them here." : brief.task}</p>
                {brief.mode === "practice" && (
                  <ul>
                    {brief.objectives.map((o, i) => (
                      <li key={i}>{o}</li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>
          <Button disabled className={styles.start}>
            Start conversation
          </Button>
          <i className={styles.home} />
        </div>
      </section>
    </div>
  )
}
type Actions = { api: StudioApi; opened: DraftView; onCancel: () => void; returnFocus?: HTMLElement | null }
export function LearnerPreview({
  api,
  opened,
  stepId,
  onCancel,
  onRepair,
  returnFocus,
}: Actions & { stepId: string | null; onRepair: (issues: FieldIssue[]) => void }) {
  const modal = useModalDismiss(onCancel, returnFocus)
  const read = useStudioRead(JSON.stringify([opened.path_id, opened.draft_revision]), (signal) =>
    api.preview(opened.path_id, opened.draft_revision, signal),
  )
  const error = read.error
  const needsReview = error?.status === 409 || error?.status === 422
  const issues = error?.fields.length ? error.fields : opened.checks
  return (
    <Dialog
      open={modal.open}
      onOpenChange={(next) => {
        if (!next) modal.dismiss()
      }}
    >
      <DialogContent
        showCloseButton={false}
        className={styles.preview}
        onCloseAutoFocus={modal.onCloseAutoFocus}
      >
        <DialogHeader className={styles.previewHeader}>
          <DialogTitle>Learner preview</DialogTitle>
          <Button variant="ghost" onClick={modal.dismiss}>
            Done
          </Button>
        </DialogHeader>
        <DialogDescription className="sr-only">
          Learner view of saved revision {opened.draft_revision} with example progress.
        </DialogDescription>
        <div className={styles.previewBody}>
          {read.state === "loading" && <p role="status">Loading learner preview…</p>}
          {error && (
            <div role="alert">
              <p>{error.message}</p>
              {needsReview && issues.length > 0 && (
                <ul aria-label="Preview issues">
                  {issues.map((issue) => (
                    <li key={issue.path + issue.code}>{issue.message}</li>
                  ))}
                </ul>
              )}
              {needsReview ? (
                <Button variant="outline" onClick={() => onRepair(issues)}>
                  {error.status === 409 ? "Review current draft" : "Repair assignment"}
                </Button>
              ) : (
                <Button variant="outline" onClick={read.reload}>
                  Retry preview
                </Button>
              )}
            </div>
          )}
          {read.state === "ready" && <LearnerProjection projection={read.data} stepId={stepId} />}
        </div>
      </DialogContent>
    </Dialog>
  )
}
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
