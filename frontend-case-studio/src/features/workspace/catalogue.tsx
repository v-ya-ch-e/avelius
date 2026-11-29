"use client"

import type { ReactNode } from "react"
import { Button } from "@/components/ui/button"
import type { PathSummary } from "@/lib/contracts"
import { builderHref, Chip, WorkspaceIcon, WorkspaceLink, type NavigationGuard } from "./shared"
import styles from "./workspace.module.css"

export function PathsCatalogue({ paths, error, onRetry, allowNavigation, emptyAction }: {
  paths: PathSummary[]; error?: string; onRetry: () => void; allowNavigation?: NavigationGuard; emptyAction?: ReactNode
}) {
  const icons = ["path-chat", "path-document", "path-idea"] as const
  return <section aria-labelledby="paths-title">
    <h1 id="paths-title" className={styles.pageTitle}>Courses</h1>
    {error ? <div role="alert" className={styles.notice}>{error}<Button variant="outline" onClick={onRetry}>Retry</Button></div>
    : !paths.length ? <div className="grid justify-items-start gap-3 rounded-xl border bg-secondary p-6">
      <h2 className="text-xl font-medium">No courses yet</h2>
      {emptyAction}
    </div>
    : <div className={styles.catalogue} role="table" aria-label="Authorized courses">
      <div className={styles.tableHeader} role="row">
        {["Course", "Structure", "Status"].map(label => <span role="columnheader" key={label}>{label}</span>)}
      </div>
      {paths.map((path, index) => <div key={path.path_id} className={styles.pathRow} role="row">
        <div className={styles.pathIntro} role="cell">
          <span className={styles.pathIcon}><WorkspaceIcon name={icons[index % icons.length]} /></span>
          <div>
            <WorkspaceLink className={styles.pathLink} href={builderHref(path.path_id)} allowNavigation={allowNavigation}>{path.title}</WorkspaceLink>
            {path.description && <p>{path.description}</p>}
          </div>
        </div>
        <div className={styles.structure} role="cell"><Chip icon="count-chat">{path.practice_count} practice {path.practice_count === 1 ? "step" : "steps"}</Chip>
          <Chip icon="count-exam">{path.exam_count} {path.exam_count === 1 ? "exam" : "exams"}</Chip></div>
        <div role="cell"><Chip icon={path.status} mint={path.status === "published"}>{path.status === "published" ? "Published" : "Draft"}</Chip></div>
        <span className={styles.rowChevron} aria-hidden="true"><WorkspaceIcon name="chevron" /></span>
      </div>)}
    </div>}
  </section>
}
