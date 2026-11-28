"use client"

import { Button } from "@/components/ui/button"
import type { PathSummary } from "@/lib/contracts"
import { builderHref, Chip, WorkspaceIcon, WorkspaceLink, type NavigationGuard } from "./shared"
import styles from "./workspace.module.css"

export function PathsCatalogue({ paths, error, onRetry, allowNavigation }: {
  paths: PathSummary[] | null; error?: string; onRetry: () => void; allowNavigation?: NavigationGuard
}) {
  const icons = ["path-chat", "path-document", "path-idea"] as const
  return <section aria-labelledby="paths-title">
    <h1 id="paths-title" className={styles.pageTitle}>Learning paths</h1>
    {error ? <div role="alert" className={styles.notice}>{error}<Button variant="outline" onClick={onRetry}>Retry</Button></div>
    : !paths ? <p role="status" className={styles.notice}>Loading learning paths…</p>
    : !paths.length ? <p className={styles.notice}>No learning paths are assigned to this workspace.</p>
    : <div className={styles.catalogue} role="table" aria-label="Authorized learning paths">
      <div className={styles.tableHeader} role="row">
        {["Path", "Structure", "Status"].map(label => <span role="columnheader" key={label}>{label}</span>)}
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
