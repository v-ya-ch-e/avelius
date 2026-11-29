"use client"

import type { ReactNode } from "react"
import { ChevronUp, CircleUserRound, LogOut } from "lucide-react"
import { DropdownMenu } from "radix-ui"
import { Badge } from "@/components/ui/badge"
import { StudioThemeToggle } from "@/components/studio-theme"
import { Button } from "@/components/ui/button"
import { SidebarNav } from "@/components/ui/sidebar"
import { WorkspaceIcon, WorkspaceLink, type NavigationGuard } from "./shared"
import styles from "./workspace.module.css"

type Location = "paths" | "builder" | "characters" | "attempts"
type Props = {
  location: Location
  displayName: string
  toolbar?: ReactNode
  onSignOut: () => void
  allowNavigation?: NavigationGuard
  children: ReactNode
}

export function WorkspaceShell({ location, displayName, toolbar, onSignOut, allowNavigation, children }: Props) {
  const primary = location === "characters" ? "Characters" : "Courses"

  return (
    <div className={styles.shell}>
      <a className={styles.skipLink} href="#studio-content">Skip to workspace</a>
      <aside className={styles.sidebar} aria-label="Case Studio sidebar">
        <div className={styles.brand}><WorkspaceIcon name="sponsor" alt="Avelios" /></div>
        <SidebarNav>
          {(["Courses", "Characters"] as const).map((name, index) =>
            <Button key={name} asChild variant="ghost" className={styles.navItem}>
              <WorkspaceLink href={index ? "/characters/" : "/paths/"} allowNavigation={allowNavigation}
                aria-current={primary === name ? "location" : undefined}>
                <WorkspaceIcon name={index ? "nav-person" : "nav-path"} /><span>{name}</span>
              </WorkspaceLink>
            </Button>)}
        </SidebarNav>
        <div className={styles.account}>
          <StudioThemeToggle className={styles.accountToggle} />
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
      <div className={styles.mainColumn}>
        {toolbar && <header className={styles.header}><div className={styles.toolbar}>{toolbar}</div></header>}
        <main className={styles.content} id="studio-content" tabIndex={-1} data-studio-enter>{children}</main>
      </div>
    </div>
  )
}

export function BuilderToolbar({ status, onPreview, onPublish, busy }: {
  status: "draft" | "published" | null
  onPreview: () => void
  onPublish: () => void
  busy?: boolean
}) {
  return <>
    {status && <Badge variant="outline" className={styles.publicationStatus} data-status={status}>
      <span aria-hidden="true" />{status === "draft" ? "Draft" : "Published"}
    </Badge>}
    <Button variant="outline" onClick={onPreview} disabled={busy}><WorkspaceIcon name="preview" />Learner preview</Button>
    <Button onClick={onPublish} disabled={busy}><WorkspaceIcon name="publish" />Publish course</Button>
  </>
}
