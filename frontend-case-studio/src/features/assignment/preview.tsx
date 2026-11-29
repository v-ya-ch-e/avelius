import { useState } from "react"
import { Button } from "@/components/ui/button"
import type { AssignmentReview } from "@/lib/contracts"
import styles from "./scenario.module.css"

export function SavedAssignmentPreview({ load }: { load: () => Promise<AssignmentReview> }) {
  const [review, setReview] = useState<AssignmentReview | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function read() {
    setBusy(true)
    setError("")
    try {
      setReview(await load())
    } catch (reason) {
      setReview(null)
      setError(reason instanceof Error ? reason.message : "The saved assignment is unavailable.")
    } finally {
      setBusy(false)
    }
  }

  return <>
    <div className={styles.sectionBar}>
      <p className={styles.muted}>{review ? `Saved draft revision ${review.draft_revision}` : "Save the step to include your current edits in this preview."}</p>
      <Button type="button" variant="outline" onClick={read} disabled={busy}>{busy ? "Loading…" : "Load saved preview"}</Button>
    </div>
    {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    {review && <div className={styles.split}>
      <section className={styles.card}>
        <h3 className={styles.sectionTitle}>Patient role</h3>
        <p className={styles.previewTitle}>{review.actor.name}</p>
        <p className="capitalize text-sm">{review.actor.voice} · {review.actor.attitude} · {review.actor.difficulty}</p>
        <dl className="grid gap-3 whitespace-pre-wrap wrap-anywhere text-sm">
          <div><dt className="font-semibold">Situation</dt><dd>{review.actor.situation}</dd></div>
          <div><dt className="font-semibold">Delivery</dt><dd>{review.actor.delivery}</dd></div>
          <div><dt className="font-semibold">Opening context</dt><dd>{review.actor.opening}</dd></div>
          <div><dt className="font-semibold">Unknown details</dt><dd>{review.actor.missing_detail_reply}</dd></div>
        </dl>
        {review.actor.facts.length > 0 && <div className={styles.rule}>
          <h4 className="font-semibold">Facts</h4>
          <ul className="mt-2 grid gap-2 text-sm wrap-anywhere">{review.actor.facts.map(fact => <li key={fact.id}>
            {fact.patient_wording} <span className={styles.muted}>· {fact.knowledge.replaceAll("_", " ")} · {fact.disclosure.replaceAll("_", " ")}</span>
            <p>{[...fact.approaches, ...fact.boundaries].join(" ")}</p>
          </li>)}</ul>
        </div>}
        {review.actor.reactions.length > 0 && <div className={styles.rule}>
          <h4 className="font-semibold">Reactions</h4>
          <dl className="mt-2 grid gap-2 text-sm wrap-anywhere">{review.actor.reactions.map(reaction => <div key={reaction.id}>
            <dt className="font-medium">{reaction.trigger}</dt><dd>{reaction.response}</dd>
          </div>)}</dl>
        </div>}
      </section>
      <section className={`${styles.card} ${styles.preview}`}>
        <h3 className={styles.sectionTitle}>Learner brief</h3>
        <p className={styles.previewTitle}>{review.brief.mode === "exam" ? "Final patient call" : review.brief.title}</p>
        {review.brief.mode === "practice" && <p className="wrap-anywhere">{review.brief.situation}</p>}
        <p className="wrap-anywhere">{review.brief.task}</p>
        {review.brief.mode === "practice" && <ul className="grid list-disc gap-1 pl-5 text-sm wrap-anywhere">
          {review.brief.objectives.map((value, index) => <li key={index}>{value}</li>)}
        </ul>}
      </section>
    </div>}
  </>
}
