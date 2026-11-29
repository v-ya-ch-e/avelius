"use client"

import type { ReactNode } from "react"
import { PencilLine } from "lucide-react"
import { Button } from "@/components/ui/button"
import type { PathSummary } from "@/lib/contracts"
import { builderHref, Chip, WorkspaceIcon, WorkspaceLink, type NavigationGuard } from "./shared"
import styles from "./workspace.module.css"

export function PathsCatalogue({ paths, error, onRetry, onEdit, allowNavigation, emptyAction }: {
  paths: PathSummary[]
  error?: string
  onRetry: () => void
  onEdit: (course: PathSummary, trigger: HTMLButtonElement) => void
  allowNavigation?: NavigationGuard
  emptyAction?: ReactNode
}) {
  const icons = ["path-chat", "path-document", "path-idea"] as const
  const published = paths.filter(course => course.status === "published").length
  const drafts = paths.length - published
  return <section aria-labelledby="paths-title">
    <h1 id="paths-title" className={`${styles.pageTitle} ${paths.length && !error ? styles.catalogueTitle : ""}`}>Courses</h1>
    {error ? <div role="alert" className={styles.notice}>{error}<Button variant="outline" onClick={onRetry}>Retry</Button></div>
    : !paths.length ? <div className="grid justify-items-start gap-3 rounded-xl bg-secondary p-6">
      <h2 className="text-xl font-medium">No courses yet</h2>
      {emptyAction}
    </div>
    : <>
    <p className={styles.catalogueSummary}>{paths.length} {paths.length === 1 ? "course" : "courses"} · {published} published · {drafts} {drafts === 1 ? "draft" : "drafts"}</p>
    <div className={styles.catalogue} role="table" aria-label="Authorized courses">
      <div className={styles.tableHeader} role="row">
        {["Course", "Structure", "Status"].map(label => <span role="columnheader" key={label}>{label}</span>)}
        <span role="columnheader" className="sr-only">Actions</span>
      </div>
      {paths.map((path, index) => <div key={path.path_id} className={styles.pathRow} role="row">
        <div className={styles.pathIntro} role="cell">
          <span className={styles.pathIcon}><WorkspaceIcon name={icons[index % icons.length]} /></span>
          <div className="min-w-0">
            <WorkspaceLink className={styles.pathLink} href={builderHref(path.path_id)} allowNavigation={allowNavigation}>{path.title}</WorkspaceLink>
            <p className="line-clamp-2 whitespace-pre-line">{path.description || "No description yet"}</p>
          </div>
        </div>
        <div className={styles.structure} role="cell">
          <span><WorkspaceIcon name="count-chat" />{path.practice_count} practice {path.practice_count === 1 ? "step" : "steps"}</span>
          <span><WorkspaceIcon name="count-exam" />{path.exam_count} {path.exam_count === 1 ? "exam" : "exams"}</span>
        </div>
        <div className={styles.pathStatus} role="cell"><Chip icon={path.status === "published" ? "published" : undefined}
          mint={path.status === "published"}>{path.status === "published" ? "Published" : "Draft"}</Chip></div>
        <div className={styles.pathActions} role="cell">
          <Button type="button" variant="ghost" size="icon" className="relative z-1 hover:bg-primary hover:text-primary-foreground dark:hover:bg-primary"
            aria-label={`Edit details for ${path.title}`} title="Edit course details"
            onClick={event => onEdit(path, event.currentTarget)}><PencilLine aria-hidden="true" /></Button>
          <span className={styles.rowChevron} aria-hidden="true"><WorkspaceIcon name="chevron" /></span>
        </div>
      </div>)}
    </div></>}
  </section>
}
