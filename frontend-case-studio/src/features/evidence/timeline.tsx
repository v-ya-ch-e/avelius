import type { Ref } from "react"
import { ChevronDown, MessagesSquare } from "lucide-react"
import type { Attempt, Transcript } from "@/lib/contracts"
import { clock, transcriptEntries } from "./transcript"
import styles from "./attempt.module.css"

export type Citation = { turn_id: string; quote: string }

function messageText(text: string, quote?: string) {
  const index = quote ? text.indexOf(quote) : -1
  if (!quote || index < 0) return text
  return <>{text.slice(0, index)}<mark>{quote}</mark>{text.slice(index + quote.length)}</>
}

export function CallTimeline({ detailsRef, transcript, status, failed, selected }: {
  detailsRef: Ref<HTMLDetailsElement>
  transcript?: Transcript
  status: Attempt["transcript_status"]
  failed: boolean
  selected: Citation | null
}) {
  const entries = transcriptEntries(transcript?.turns ?? [])
  return <details ref={detailsRef} className={styles.timeline}>
    <summary className={styles.timelineSummary}>
      <MessagesSquare aria-hidden="true" />
      <span>Call timeline</span>
      <ChevronDown className={styles.timelineChevron} aria-hidden="true" />
    </summary>
    {!transcript || entries.length === 0 ? <p className={styles.transcriptEmpty} role="status">
      {failed ? "The call transcript could not be loaded."
        : !transcript ? "Loading transcript…"
        : status === "pending" ? "The call transcript is being prepared." : "No dialogue is available for this call."}
    </p> : <div className={styles.transcript} tabIndex={0} role="region" aria-label="Call transcript">
      {status === "partial" && <p className={styles.transcriptNotice}>This transcript contains gaps.</p>}
      <ol className={styles.messages} role="list">{entries.map(entry => {
        const { turn } = entry
        const speaker = turn.speaker === "student" ? "Learner" : "Patient"
        const at = clock(turn.start_ms)
        if (entry.kind === "gap") {
          const until = clock(entry.last.start_ms)
          return <li key={turn.id} className={styles.gap}>
            <span>{at === until ? at : `${at}–${until}`} · {speaker} wording unavailable{entry.interrupted && " · Interrupted"}</span>
          </li>
        }
        return <li key={turn.id} id={`turn-${turn.id}`} tabIndex={-1} data-speaker={turn.speaker} className={styles.message}>
          <p className={styles.messageLabel}>{speaker} · {at}
            {turn.interrupted && " · Interrupted"}{turn.finality === "provisional" && " · Provisional"}</p>
          <p className={styles.bubble}>{messageText(entry.text, selected?.turn_id === turn.id ? selected.quote : undefined)}</p>
        </li>
      })}</ol>
    </div>}
  </details>
}
