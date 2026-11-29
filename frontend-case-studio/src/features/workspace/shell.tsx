"use client"

import { ViewTransition, type ReactNode } from "react"
import { ChevronUp, CircleUserRound, LogOut } from "lucide-react"
import { DropdownMenu } from "radix-ui"
import { Badge } from "@/components/ui/badge"
import { StudioThemeToggle } from "@/components/studio-theme"
import { StudioWordmark } from "@/components/studio-wordmark"
import { Button } from "@/components/ui/button"
import { SidebarNav } from "@/components/ui/sidebar"
import type { StudioAccount } from "@/lib/api"
import { WorkspaceIcon, WorkspaceLink, type NavigationGuard } from "./shared"
import styles from "./workspace.module.css"

type Props = {
  pathname: string | null
  resumeCourseHref: string
  account: Pick<StudioAccount, "display_name"> & Partial<Pick<StudioAccount, "email">>
  onSignOut: () => void
  allowNavigation?: NavigationGuard
  children: ReactNode
}

export function WorkspaceShell({ pathname, resumeCourseHref, account, onSignOut, allowNavigation, children }: Props) {
  const route = pathname?.replace(/\/$/, "")
  const primary = route === "/characters" ? "Characters" : route === "/results" ? "Student results" : "Courses"
  const destinations = [
    { name: "Courses", href: primary === "Courses" ? "/paths/" : resumeCourseHref, icon: <WorkspaceIcon name="nav-path" /> },
    { name: "Characters", href: "/characters/", icon: <WorkspaceIcon name="nav-person" /> },
    { name: "Student results", href: "/results/", icon: <WorkspaceIcon name="nav-results" /> },
  ]
  const accountName = account.email ? account.display_name : undefined

  return (
    <div className={styles.shell}>
      <a className={styles.skipLink} href="#studio-content">Skip to workspace</a>
      <aside className={styles.sidebar} aria-label="Case Studio sidebar">
        <div className={styles.brand}><StudioWordmark /></div>
        <SidebarNav className={styles.navigation}>
          {destinations.map(({ name, href, icon }) =>
            <Button key={name} asChild variant="ghost" className={styles.navItem}>
              <WorkspaceLink href={href} allowNavigation={allowNavigation}
                aria-current={primary === name ? "location" : undefined}>
                {icon}<span>{name}</span>
              </WorkspaceLink>
            </Button>)}
        </SidebarNav>
        <div className={styles.account}>
          <StudioThemeToggle className={styles.themeToggle} />
          <DropdownMenu.Root>
            <DropdownMenu.Trigger asChild>
              <Button type="button" variant="ghost" className={`${styles.accountToggle} max-w-full min-w-0`}
                aria-label={`Account for ${account.display_name}`}>
                <CircleUserRound aria-hidden="true" className="size-5" />
                <span className={`${styles.accountName} min-w-0 truncate`} title={accountName}>{accountName ?? "Educator"}</span>
                <ChevronUp aria-hidden="true" className={`${styles.accountChevron} ml-auto size-4 text-muted-foreground`} />
              </Button>
            </DropdownMenu.Trigger>
            <DropdownMenu.Portal>
              <DropdownMenu.Content align="start" side="top" sideOffset={8} collisionPadding={12}
                className={`${styles.accountMenu} z-50 max-w-[min(18rem,calc(100vw-2rem))] min-w-40 rounded-md border bg-popover p-1.5 text-popover-foreground shadow-md`}>
                <DropdownMenu.Label className="grid gap-0.5 px-3 py-2 text-sm wrap-anywhere">
                  <span className="font-medium">{account.display_name}</span>
                  {account.email && <span className="text-xs text-muted-foreground">{account.email}</span>}
                </DropdownMenu.Label>
                <DropdownMenu.Separator className="my-1 border-t" />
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

export function WorkspacePage({ breadcrumbs, toolbar, loading, stickyHeader, children }: {
  breadcrumbs?: ReactNode
  toolbar?: ReactNode
  loading?: boolean
  stickyHeader?: boolean
  children: ReactNode
}) {
  return <>
    {breadcrumbs || toolbar ? <header className={stickyHeader ? `${styles.header} ${styles.courseBar}` : styles.header}>
      {breadcrumbs && <div className={styles.breadcrumbs}>{breadcrumbs}</div>}
      {toolbar && <div className={styles.toolbar}>{toolbar}</div>}
    </header>
      : <div className={styles.header} aria-hidden="true" />}
    <main className={styles.content} id="studio-content" tabIndex={-1} data-studio-enter={!loading || undefined}>
      {children}
    </main>
  </>
}

export function BuilderToolbar({ status, onPublish, busy, invite }: {
  status: "draft" | "published" | null
  onPublish: () => void
  busy?: boolean
  invite?: ReactNode
}) {
  return <>
    {status && <Badge variant="outline" className={styles.publicationStatus} data-status={status}>
      <span aria-hidden="true" />{status === "draft" ? "Draft" : "Published"}
    </Badge>}
    {invite}
    <Button onClick={onPublish} disabled={busy} aria-label="Publish course">
      <WorkspaceIcon name="publish" /><span>Publish<span className={styles.courseActionSuffix}> course</span></span>
    </Button>
  </>
}
