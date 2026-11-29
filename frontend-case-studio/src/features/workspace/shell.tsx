"use client"

import { ViewTransition, type ReactNode } from "react"
import { ChevronUp, CircleUserRound, LogOut } from "lucide-react"
import { DropdownMenu } from "radix-ui"
import { Badge } from "@/components/ui/badge"
import { StudioThemeToggle } from "@/components/studio-theme"
import { Button } from "@/components/ui/button"
import { SidebarNav } from "@/components/ui/sidebar"
import { WorkspaceIcon, WorkspaceLink, type NavigationGuard } from "./shared"
import styles from "./workspace.module.css"

type Props = {
  pathname: string | null
  resumeCourseHref: string
  displayName: string
  onSignOut: () => void
  allowNavigation?: NavigationGuard
  children: ReactNode
}

export function WorkspaceShell({ pathname, resumeCourseHref, displayName, onSignOut, allowNavigation, children }: Props) {
  const primary = pathname?.replace(/\/$/, "") === "/characters" ? "Characters" : "Courses"
  const coursesHref = primary === "Characters" ? resumeCourseHref : "/paths/"

  return (
    <div className={styles.shell}>
      <a className={styles.skipLink} href="#studio-content">Skip to workspace</a>
      <aside className={styles.sidebar} aria-label="Case Studio sidebar">
        <div className={styles.brand}><WorkspaceIcon name="sponsor" alt="Avelios" /></div>
        <SidebarNav>
          {(["Courses", "Characters"] as const).map((name, index) =>
            <Button key={name} asChild variant="ghost" className={styles.navItem}>
              <WorkspaceLink href={index ? "/characters/" : coursesHref} allowNavigation={allowNavigation}
                aria-current={primary === name ? "location" : undefined}>
                <WorkspaceIcon name={index ? "nav-person" : "nav-path"} /><span>{name}</span>
              </WorkspaceLink>
            </Button>)}
        </SidebarNav>
        <div className={styles.account}>
          <StudioThemeToggle className={styles.themeToggle} />
          <DropdownMenu.Root>
            <DropdownMenu.Trigger asChild>
              <Button type="button" variant="ghost" className={styles.accountToggle} aria-label={`Account for ${displayName}`}>
                <CircleUserRound aria-hidden="true" className="size-5" />
                <span>Educator</span>
                <ChevronUp aria-hidden="true" className="ml-auto size-4 text-muted-foreground" />
              </Button>
            </DropdownMenu.Trigger>
            <DropdownMenu.Portal>
              <DropdownMenu.Content align="start" side="top" sideOffset={8}
                className="z-50 min-w-40 rounded-md border bg-popover p-1.5 text-popover-foreground shadow-md">
                <DropdownMenu.Item className="flex cursor-default items-center gap-2 rounded-sm px-3 py-2 text-sm outline-none data-highlighted:bg-accent"
                  onSelect={(event) => {
                    if (allowNavigation && !allowNavigation()) event.preventDefault()
                    else onSignOut()
                  }}>
                  <LogOut aria-hidden="true" className="size-4" />Sign out
                </DropdownMenu.Item>
              </DropdownMenu.Content>
            </DropdownMenu.Portal>
          </DropdownMenu.Root>
        </div>
      </aside>
      <ViewTransition key={pathname} name="studio-workspace" default="none" share="studio-route">
        <div className={styles.mainColumn}>{children}</div>
      </ViewTransition>
    </div>
  )
}

export function WorkspacePage({ breadcrumbs, toolbar, loading, children }: {
  breadcrumbs?: ReactNode
  toolbar?: ReactNode
  loading?: boolean
  children: ReactNode
}) {
  return <>
    {breadcrumbs || toolbar ? <header className={styles.header}>
      {breadcrumbs && <div className={styles.breadcrumbs}>{breadcrumbs}</div>}
      {toolbar && <div className={styles.toolbar}>{toolbar}</div>}
    </header>
      : <div className={styles.header} aria-hidden="true" />}
    <main className={styles.content} id="studio-content" tabIndex={-1} data-studio-enter={!loading || undefined}>
      {children}
    </main>
  </>
}

export function BuilderToolbar({ status, onPublish, busy }: {
  status: "draft" | "published" | null
  onPublish: () => void
  busy?: boolean
}) {
  return <>
    {status && <Badge variant="outline" className={styles.publicationStatus} data-status={status}>
      <span aria-hidden="true" />{status === "draft" ? "Draft" : "Published"}
    </Badge>}
    <Button onClick={onPublish} disabled={busy}><WorkspaceIcon name="publish" />Publish course</Button>
  </>
}
