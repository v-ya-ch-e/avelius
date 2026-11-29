import Link from "next/link"
import { ArrowUpRight, ChartNoAxesColumnIncreasing, ClipboardCheck, UserRound, UsersRound } from "lucide-react"
import { Button } from "@/components/ui/button"
import type { StudentResultsPage } from "@/lib/contracts"
import styles from "./results.module.css"

const formatCount = new Intl.NumberFormat("en").format
const shortDate = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric" })
type ResultAttempt = NonNullable<StudentResultsPage["items"][number]["latest_attempt"]>

export function ResultsOverview({ summary, assignmentSelected }: {
  summary: StudentResultsPage["summary"]
  assignmentSelected: boolean
}) {
  const { student_count: total, active_student_count: active, scored_attempt_count: scored, average_score_percent: average } = summary
  const scope = assignmentSelected ? "this assignment" : "this version"
  return <dl className={styles.metrics} aria-label="Results overview">
    <div className={styles.metric}>
      <dt><UsersRound aria-hidden="true" /> Students</dt>
      <dd>{formatCount(total)}</dd>
      <dd>Course enrollments and recorded students</dd>
    </div>
    <div className={styles.metric}>
      <dt><ClipboardCheck aria-hidden="true" /> Students with attempts</dt>
      <dd>{formatCount(active)}</dd>
      <dd>Recorded in {scope}</dd>
    </div>
    <div className={styles.metric} data-highlight>
      <dt><ChartNoAxesColumnIncreasing aria-hidden="true" /> Average score</dt>
      <dd>{average === null ? <><span aria-hidden="true">—</span><span className="sr-only">No score</span></>
        : `${average}%`}</dd>
      <dd>{scored ? `Across ${formatCount(scored)} scored ${scored === 1 ? "attempt" : "attempts"}` : "No scored attempts yet"}</dd>
    </div>
  </dl>
}

function attemptStatus(attempt: ResultAttempt) {
  if (attempt.phase === "joining") return "Connecting"
  if (attempt.phase === "active") return "In progress"
  if (attempt.outcome === "failed_to_start") return "Failed to start"
  if (attempt.review_status === "available") return attempt.assessable_count === 0 ? "No assessable objectives" : "No score available"
  if (attempt.review_status === "failed") return "Review failed"
  if (attempt.review_status === "unavailable") return "Review unavailable"
  return "Awaiting review"
}

function LatestScore({ attempt }: { attempt: ResultAttempt | null }) {
  if (!attempt || attempt.score_percent === null) {
    return <span className={styles.muted}>{attempt ? attemptStatus(attempt) : "—"}</span>
  }
  return <>
    <div className={styles.scoreLine}>
      <strong>{attempt.score_percent}%</strong>
      {attempt.passed !== null && <span className={styles.status} data-passed={attempt.passed}>
        {attempt.passed ? "Passed" : "Not passed"}
      </span>}
    </div>
    {attempt.assessable_count !== null && attempt.objective_count !== null &&
      <span className={styles.secondary}>{attempt.assessable_count} of {attempt.objective_count} objectives assessable</span>}
  </>
}

export function ResultsTable({ data }: { data: StudentResultsPage }) {
  const steps = new Map(data.steps.map(step => [step.step_id, step]))
  const totalAssignments = data.step_id ? 1 : data.steps.length
  return <table className={styles.table} role="table">
    <caption className="sr-only">Student results for the selected publication and assignment filter</caption>
    <thead role="rowgroup"><tr role="row">
      <th scope="col" role="columnheader">Student</th>
      <th scope="col" role="columnheader">Assignments passed</th>
      <th scope="col" role="columnheader">Attempts</th>
      <th scope="col" role="columnheader">Latest attempt</th>
      <th scope="col" role="columnheader">Latest score</th>
      <th scope="col" role="columnheader"><span className="sr-only">Evidence</span></th>
    </tr></thead>
    <tbody role="rowgroup">{data.items.map(student => {
      const attempt = student.latest_attempt
      const assignment = attempt ? steps.get(attempt.step_id) : null
      const name = student.display_name ?? `Student ${student.student_id.slice(0, 6).toUpperCase()}`
      const initials = student.display_name?.split(/\s+/u).slice(0, 2)
        .map(part => Array.from(part)[0]?.toUpperCase()).join("")
      const evidence = attempt && new URLSearchParams({
        path: data.path_id, publication: data.publication_id, step: attempt.step_id, attempt: attempt.id,
      })
      return <tr key={student.student_id} role="row">
        <th className={styles.student} scope="row" role="rowheader">
          <div className={styles.identity}>
            <span className={styles.avatar} aria-hidden="true">{initials || <UserRound />}</span>
            <span>{name}</span>
          </div>
        </th>
        <td className={styles.progress} role="cell">
          <span className={styles.fieldLabel} aria-hidden="true">Assignments passed</span>
          <div className={styles.progressValue}>
            <span>{student.passed_step_count} <span className={styles.muted}>/ {totalAssignments}</span></span>
            {totalAssignments > 0 && <progress aria-hidden="true" value={student.passed_step_count} max={totalAssignments} />}
          </div>
        </td>
        <td className={styles.attempts} role="cell">
          <span className={styles.fieldLabel} aria-hidden="true">Attempts</span>
          {formatCount(student.attempt_count)}
        </td>
        <td className={styles.latest} role="cell">
          <span className={styles.fieldLabel} aria-hidden="true">Latest attempt</span>
          {attempt ? <>
            <strong>{assignment?.title}</strong>
            <span className={styles.secondary}>
              <time dateTime={attempt.created_at}>{shortDate.format(new Date(attempt.created_at))}</time>
              {attempt.outcome === "interrupted" && " · Interrupted"}
            </span>
          </> : <span className={styles.muted}>No attempts yet</span>}
        </td>
        <td className={styles.score} role="cell">
          <span className={styles.fieldLabel} aria-hidden="true">Latest score</span>
          <LatestScore attempt={attempt} />
        </td>
        <td className={styles.action} role="cell">
          {evidence && <Button asChild size="icon" variant="outline" className={styles.attemptLink}>
            <Link href={`/attempts/?${evidence}#attempt-heading`}
              aria-label={`View ${name}’s attempt for ${assignment?.title}`} title="View attempt evidence">
              <ArrowUpRight aria-hidden="true" />
              <span className={styles.actionText}>View attempt</span>
            </Link>
          </Button>}
        </td>
      </tr>
    })}</tbody>
  </table>
}
