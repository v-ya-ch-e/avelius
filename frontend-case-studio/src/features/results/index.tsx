"use client"

import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { useState } from "react"
import {
  ArrowUpRight, BookOpen, ChevronLeft, ChevronRight, ClipboardList, RefreshCw, UsersRound, type LucideIcon,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { SelectField } from "@/components/ui/select-field"
import { builderHref } from "@/features/workspace"
import { useStudioRead, type StudioApi } from "@/lib/api"
import type { StudentResultsPage, Workspace } from "@/lib/contracts"
import { ResultsOverview, ResultsTable } from "./results-table"
import styles from "./results.module.css"

const ALL_ASSIGNMENTS = ""
const FIRST_PAGE = [null]
const publicationDate = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric" })

export function StudentResults({ api, workspace }: {
  api: Pick<StudioApi, "publications" | "studentResults">
  workspace: Workspace
}) {
  const router = useRouter()
  const params = useSearchParams()
  const course = workspace.paths.find(item => item.path_id === params.get("path"))
    ?? workspace.paths.find(item => item.status === "published")
    ?? workspace.paths.find(item => item.path_id === workspace.current_path_id)
    ?? workspace.paths[0]
  const pathId = course?.path_id
  const history = useStudioRead(pathId ? JSON.stringify([workspace.educator_id, pathId]) : null,
    signal => api.publications(pathId!, signal))
  const publications = history.data
  const latest = publications?.[0]
  const publication = publications?.find(item => item.publication_id === params.get("publication")) ?? latest
  const publicationId = publication?.publication_id
  const stepId = publicationId === params.get("publication") ? params.get("step") : null
  const scopeKey = JSON.stringify([workspace.educator_id, pathId, publicationId, stepId])
  const [pagination, setPagination] = useState<{ key: string; cursors: (string | null)[]; paged?: boolean }>(
    { key: scopeKey, cursors: FIRST_PAGE },
  )
  const cursors = pagination.key === scopeKey ? pagination.cursors : FIRST_PAGE
  if (pagination.key !== scopeKey) setPagination({ key: scopeKey, cursors: FIRST_PAGE })
  const cursor = cursors.at(-1) ?? null
  const scope = pathId && publicationId ? { pathId, publicationId, stepId } : null
  const results = useStudioRead(scope ? JSON.stringify([scopeKey, cursor]) : null,
    signal => api.studentResults(scope!, cursor, signal))
  const [knownSteps, setKnownSteps] = useState<{ key: string; steps: StudentResultsPage["steps"] }>()
  const publicationKey = JSON.stringify([workspace.educator_id, pathId, publicationId])
  if (results.data && knownSteps?.steps !== results.data.steps) {
    setKnownSteps({ key: publicationKey, steps: results.data.steps })
  }
  const steps = knownSteps?.key === publicationKey ? knownSteps.steps : []
  const options = [
    { value: ALL_ASSIGNMENTS, label: "All assignments" },
    ...steps.map(step => ({ value: step.step_id, label: step.mode === "exam" ? `${step.title} · Exam` : step.title })),
  ]
  const loading = history.state === "loading" || results.state === "loading"

  function select(nextPathId: string, nextPublication?: string, nextStep?: string) {
    const query = new URLSearchParams({ path: nextPathId })
    if (nextPublication) query.set("publication", nextPublication)
    if (nextStep) query.set("step", nextStep)
    router.push(`/results/?${query}`, { scroll: false })
  }

  function refresh() {
    setPagination({ key: scopeKey, cursors: FIRST_PAGE })
    history.reload()
    results.reload()
  }

  return <div className={styles.page}>
    <header className={styles.heading}>
      <div>
        <h1>Student results</h1>
        <p>Review how students are doing on your published assignments.</p>
      </div>
      {pathId && <Button type="button" variant="outline" aria-disabled={loading}
        onClick={() => { if (!loading) refresh() }}>
        <RefreshCw aria-hidden="true" /> Refresh results
      </Button>}
    </header>

    {course && <div className={styles.filters} role="group" aria-label="Result filters">
      <div>
        <label htmlFor="results-course">Course</label>
        <SelectField id="results-course" value={pathId}
          options={workspace.paths.map(item => ({ value: item.path_id, label: item.title }))}
          onValueChange={value => select(value)} />
      </div>
      <div>
        <label htmlFor="results-publication">Publication</label>
        <SelectField id="results-publication" value={publicationId}
          placeholder={history.state === "loading" ? "Loading versions…" : "No version available"}
          options={(publications ?? []).map(item => ({
            value: item.publication_id,
            label: `Version ${item.version_number} · ${item === latest ? "Latest" : publicationDate.format(new Date(item.published_at))}`,
          }))}
          onValueChange={value => select(course.path_id, value)} />
      </div>
      <div>
        <label htmlFor="results-assignment">Assignment</label>
        <SelectField id="results-assignment" value={stepId ?? ALL_ASSIGNMENTS}
          options={options} disabled={steps.length === 0}
          onValueChange={value => select(course.path_id, publicationId, value)} />
      </div>
    </div>}

    {!pathId ? <ResultsMessage icon={BookOpen} title="Create a course to see results"
      message="Student results will appear here once a course is published and students join."
      action={<Button variant="outline" asChild><Link href="/paths/">Open Courses <ArrowUpRight aria-hidden="true" /></Link></Button>} />
      : history.error ? <ResultsMessage icon={ClipboardList} title="Publications could not load"
        message={history.error.message} error
        action={<Button variant="outline" onClick={history.reload}>Retry</Button>} />
      : history.state === "ready" && !publication ? <ResultsMessage icon={BookOpen} title="This course has no published version"
        message="Publish the course to let students start their assignments."
        action={<Button variant="outline" asChild><Link href={builderHref(pathId)}>Open course <ArrowUpRight aria-hidden="true" /></Link></Button>} />
      : results.error ? <ResultsMessage icon={ClipboardList} title="Student results could not load"
        message={results.error.message} error
        action={<>
          <Button variant="outline" onClick={results.reload}>Retry</Button>
          {stepId && <Button variant="outline" onClick={() => select(pathId, publicationId)}>Clear assignment filter</Button>}
        </>} />
      : !results.data ? <div className={styles.loading} role="status">
        <span>Loading student results…</span>
        <div aria-hidden="true" className={styles.loadingMetrics}><i /><i /><i /></div>
        <div aria-hidden="true" className={styles.loadingTable} />
      </div>
      : <>
        <ResultsOverview summary={results.data.summary} assignmentSelected={stepId !== null} />
        <section className={styles.panel} aria-labelledby="results-table-heading">
          <div className={styles.panelHeading}>
            <div>
              <h2 id="results-table-heading">Students</h2>
              <p>Progress and the latest original attempt for each student.</p>
            </div>
          </div>
          {results.data.items.length ? <ResultsTable data={results.data} />
            : <ResultsMessage icon={UsersRound}
              title={cursors.length > 1 ? "No students on this page" : "No students yet"}
              message={cursors.length > 1 ? "Return to the previous page to see student results."
                : "Students will appear here after joining the course or making their first attempt."} />}
        </section>
      </>}
    {scope && (pagination.paged || results.data?.next_cursor) &&
      <nav className={styles.pagination} aria-label="Student result pages">
        <Button variant="outline" type="button" aria-disabled={cursors.length === 1 || loading}
          onClick={() => {
            if (cursors.length > 1 && !loading) setPagination({ ...pagination, cursors: cursors.slice(0, -1) })
          }}>
          <ChevronLeft aria-hidden="true" /> Previous
        </Button>
        <span aria-live="polite">Page {cursors.length}</span>
        <Button variant="outline" type="button" aria-disabled={!results.data?.next_cursor || loading}
          onClick={() => {
            if (results.data?.next_cursor && !loading) {
              setPagination({ key: scopeKey, cursors: [...cursors, results.data.next_cursor], paged: true })
            }
          }}>
          Next <ChevronRight aria-hidden="true" />
        </Button>
      </nav>}
  </div>
}

function ResultsMessage({ icon: Icon, title, message, action, error = false }: {
  icon: LucideIcon
  title: string
  message: string
  action?: React.ReactNode
  error?: boolean
}) {
  return <div className={styles.message}>
    <span className={styles.messageIcon}><Icon aria-hidden="true" /></span>
    <div role={error ? "alert" : undefined}><h3>{title}</h3><p>{message}</p></div>
    {action && <div className={styles.messageActions}>{action}</div>}
  </div>
}
