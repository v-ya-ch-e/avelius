"use client"

import { useState, type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import { SidebarNav } from "@/components/ui/sidebar"
import { Breadcrumb, BreadcrumbItem, BreadcrumbLink, BreadcrumbList, BreadcrumbPage, BreadcrumbSeparator } from "@/components/ui/breadcrumb"
import { builderHref, WorkspaceIcon, WorkspaceLink, type NavigationGuard } from "./shared"
import styles from "./workspace.module.css"

type Location = "paths" | "builder" | "characters" | "attempts"
type Props = {
  location: Location
  displayName: string
  pathTitle?: string
  pathId?: string
  toolbar?: ReactNode
  onSignOut: () => void
  allowNavigation?: NavigationGuard
  children: ReactNode
}

export function WorkspaceShell({ location, displayName, pathTitle, pathId, toolbar, onSignOut, allowNavigation, children }: Props) {
  const [collapsed, setCollapsed] = useState(false)
  const [accountOpen, setAccountOpen] = useState(false)
  const primary = location === "characters" ? "Characters" : "Learning paths"
  const pathLocation = location === "builder" || location === "attempts"
  const initials = displayName.trim().split(/\s+/u).slice(0, 2).map(part => Array.from(part)[0]).join("").toLocaleUpperCase()

  return (
    <div className={styles.shell} data-collapsed={collapsed}>
      <a className={styles.skipLink} href="#studio-content">Skip to workspace</a>
      <aside className={styles.sidebar} id="studio-sidebar" aria-label="Case Studio sidebar" hidden={collapsed}>
        <div className={styles.brand}><WorkspaceIcon name="sponsor" alt="Avelios" /></div>
        <SidebarNav>
          {(["Learning paths", "Characters"] as const).map((name, index) =>
            <WorkspaceLink key={name} href={index ? "/characters/" : "/paths/"} allowNavigation={allowNavigation}
              className={styles.navItem} data-active={primary === name} aria-current={primary === name ? "location" : undefined}>
              <WorkspaceIcon name={index ? "nav-person" : "nav-path"} /><span>{name}</span>
            </WorkspaceLink>)}
        </SidebarNav>
        <div className={styles.account}>
          <button type="button" className={styles.accountToggle} aria-expanded={accountOpen} aria-controls="educator-account"
            aria-label={`Account for ${displayName}`} onClick={() => setAccountOpen(!accountOpen)}>
            <span aria-hidden="true" className={styles.initials}>{initials}</span>
            <span><strong>{displayName}</strong><small>Educator workspace</small></span>
          </button>
          <div hidden={!accountOpen} id="educator-account">
            <Button variant="outline" size="sm" onClick={() => { if (!allowNavigation || allowNavigation()) onSignOut() }}>Sign out</Button>
          </div>
        </div>
      </aside>
      <div className={styles.mainColumn}>
        <header className={styles.header}>
          <Button variant="ghost" size="icon" className={styles.sidebarToggle}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-controls="studio-sidebar" aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}>
            <WorkspaceIcon name="collapse" />
          </Button>
          <Breadcrumb>
            <BreadcrumbList className={styles.crumbList}>
              <BreadcrumbItem>Case Studio</BreadcrumbItem>
              <BreadcrumbSeparator>›</BreadcrumbSeparator>
              <BreadcrumbItem>{pathLocation ?
                <BreadcrumbLink asChild><WorkspaceLink href="/paths/" allowNavigation={allowNavigation}>Learning paths</WorkspaceLink></BreadcrumbLink>
                : <BreadcrumbPage>{primary}</BreadcrumbPage>}</BreadcrumbItem>
              {pathLocation && pathTitle && <>
                <BreadcrumbSeparator>›</BreadcrumbSeparator>
                <BreadcrumbItem>{location === "attempts" && pathId ?
                  <BreadcrumbLink asChild><WorkspaceLink href={builderHref(pathId)} allowNavigation={allowNavigation}>{pathTitle}</WorkspaceLink></BreadcrumbLink>
                  : <BreadcrumbPage>{pathTitle}</BreadcrumbPage>}</BreadcrumbItem>
              </>}
              {location === "attempts" && <><BreadcrumbSeparator>›</BreadcrumbSeparator><BreadcrumbItem><BreadcrumbPage>Attempts</BreadcrumbPage></BreadcrumbItem></>}
            </BreadcrumbList>
          </Breadcrumb>
          {toolbar && <div className={styles.toolbar}>{toolbar}</div>}
        </header>
        <main className={styles.content} id="studio-content" tabIndex={-1}>{children}</main>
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
    {status && <span className={styles.publicationStatus}><i aria-hidden="true" />{status === "draft" ? "Draft" : "Published"}</span>}
    <Button size="sm" variant="secondary" onClick={onPreview} disabled={busy}><WorkspaceIcon name="preview" />Learner preview</Button>
    <Button size="sm" onClick={onPublish} disabled={busy}><WorkspaceIcon name="publish" />Publish path</Button>
  </>
}
