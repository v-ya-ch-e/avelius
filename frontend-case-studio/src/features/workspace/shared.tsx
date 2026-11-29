"use client"

import Link from "next/link"
import type { ComponentProps, ReactNode } from "react"
import { Badge } from "@/components/ui/badge"
import styles from "./workspace.module.css"

export function builderHref(pathId: string, stepId?: string | null, lessonId?: string | null) {
  const params = new URLSearchParams({ path: pathId })
  if (lessonId) params.set("lesson", lessonId)
  if (stepId) params.set("step", stepId)
  return `/builder/?${params}`
}

export type NavigationGuard = () => boolean

export function WorkspaceLink({ allowNavigation, ...props }: ComponentProps<typeof Link> & {
  allowNavigation?: NavigationGuard
}) {
  return <Link {...props} onNavigate={event => {
    if (allowNavigation && !allowNavigation()) event.preventDefault()
    else props.onNavigate?.(event)
  }} />
}

type IconName = "nav-path" | "nav-person" | "sponsor" | "collapse" | "path-chat" | "path-document" | "path-idea"
  | "count-chat" | "count-exam" | "draft" | "published" | "chevron" | "plus" | "student" | "exam-small"
  | "person-small" | "chevron-small" | "objectives" | "edit" | "topic" | "person"
  | "difficulty" | "publish"

export function WorkspaceIcon({ name, alt = "" }: { name: IconName; alt?: string }) {
  // Each packaged SVG carries its intended intrinsic dimensions from the design.
  // eslint-disable-next-line @next/next/no-img-element
  return <img className={styles.icon} alt={alt} src={`/workspace/${name}.svg`} />
}

export function Chip({ children, icon, mint = false }: { children: ReactNode; icon?: IconName; mint?: boolean }) {
  return <Badge className={mint ? styles.mintChip : styles.chip}>
    {icon && <WorkspaceIcon name={icon} />}{children}
  </Badge>
}
