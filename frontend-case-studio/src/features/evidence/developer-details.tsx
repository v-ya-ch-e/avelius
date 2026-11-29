import { Info, X } from "lucide-react"
import { Popover } from "radix-ui"
import { Button } from "@/components/ui/button"
import type { Detail } from "@/lib/contracts"
import styles from "./attempt.module.css"

export function DeveloperDetails({ detail: { attempt, pin }, publicationNumber, outcome, reviewStatus }: {
  detail: Detail
  publicationNumber: number
  outcome: string
  reviewStatus: string
}) {
  const properties = {
    "Call outcome": outcome,
    "Transcript completeness": attempt.transcript_status,
    "Review status": reviewStatus,
    "Attempt ID": attempt.id,
    "Publication ID": pin.publication_id,
    "Step ID": pin.step_id,
    "Case ID": pin.case_id,
    "Case revision": pin.case_revision,
    "Character ID": pin.character_id,
    "Character revision": pin.character_revision,
    "Published rubric": `Version ${publicationNumber} · step ${pin.step_id}`,
    "Reviewer policy": pin.reviewer_policy_version,
    "Transcript revision": attempt.transcript_revision,
  }
  return <Popover.Root>
    <Popover.Trigger asChild>
      <Button type="button" variant="ghost" size="icon" className={styles.info}
        aria-label="Developer details" title="Developer details">
        <Info aria-hidden="true" />
      </Button>
    </Popover.Trigger>
    <Popover.Portal>
      <Popover.Content align="end" sideOffset={8} collisionPadding={12} aria-labelledby="developer-details-title"
        className={styles.developerDetails}>
        <div className={styles.developerHeading}>
          <h3 id="developer-details-title">Developer details</h3>
          <Popover.Close asChild>
            <Button type="button" variant="ghost" size="icon-sm" aria-label="Close developer details"><X aria-hidden="true" /></Button>
          </Popover.Close>
        </div>
        <dl>{Object.entries(properties).map(([term, value]) => <div key={term}>
          <dt>{term}</dt><dd>{value}</dd>
        </div>)}</dl>
      </Popover.Content>
    </Popover.Portal>
  </Popover.Root>
}
