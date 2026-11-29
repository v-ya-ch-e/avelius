import { StudioWordmark } from "@/components/studio-wordmark"
import { WorkspacePage } from "@/features/workspace/shell"
import workspace from "@/features/workspace/workspace.module.css"
import { cn } from "@/lib/utils"
import styles from "./workspace-loading.module.css"

type ToolbarLayout = "list" | "cards" | "builder"
type Layout = ToolbarLayout | "evidence" | "results"
type Props = { message: string; layout?: Layout; showHeading?: boolean }

export function StudioStartup({ active }: { active: boolean }) {
  return <div className={styles.startup} data-studio-startup data-dismissed={!active || undefined}
    aria-hidden={!active || undefined}>
    <div className="flex flex-col items-center gap-5 text-center" role="status">
      <StudioWordmark />
      <span className={styles.spinner} aria-hidden="true" />
      <span className="text-sm">Opening Case Studio…</span>
    </div>
  </div>
}

function Block({ className = "" }: { className?: string }) {
  return <span className={cn(styles.block, "rounded-full", className)} />
}

function CharacterCards() {
  return <div className="grid gap-x-3 gap-y-5 md:grid-cols-2 xl:grid-cols-3">
    {[0, 1].map(item => (
      <div key={item} className="flex min-h-[170px] flex-col gap-4 rounded-[24px] border bg-secondary p-4">
        <div className="flex items-center gap-4 border-b pb-3">
          <Block className="size-12 shrink-0 rounded-full" />
          <Block className="h-5 w-28" />
          <Block className="ml-auto size-9 shrink-0 rounded-md" />
        </div>
        <div className="flex flex-wrap gap-2">
          <Block className="h-7 w-24" /><Block className="h-7 w-20" /><Block className="h-7 w-24" />
        </div>
      </div>
    ))}
  </div>
}

function CourseRows() {
  return <div className={workspace.catalogue}>
    <div className={workspace.tableHeader}>
      <Block className="h-3 w-16" /><Block className="h-3 w-16" /><Block className="h-3 w-12" />
    </div>
    {[0, 1, 2].map(item => (
      <div key={item} className={workspace.pathRow}>
        <div className={workspace.pathIntro}>
          <Block className={`${workspace.pathIcon} ${styles.thumbnail}`} />
          <div className="grid min-w-0 flex-1 gap-2">
            <Block className="h-4 w-2/3" /><Block className="h-3 w-full max-w-52" />
          </div>
        </div>
        <Block className="h-6 w-24 max-w-full" />
        <Block className="h-6 w-16 max-w-full" />
      </div>
    ))}
  </div>
}

function BuilderPanels() {
  return <div className={workspace.builder}>
    <div className={styles.panel}>
      <div className="flex items-center justify-between gap-4">
        <Block className="h-4 w-20" /><Block className="h-8 w-28 rounded-md" />
      </div>
      {[0, 1].map(item => (
        <div key={item} className="grid gap-3 rounded-xl border p-3">
          <Block className="h-4 w-2/5" /><Block className="h-16 w-full rounded-lg" />
        </div>
      ))}
    </div>
    <div className={styles.panel}>
      <Block className="h-4 w-24" />
      <Block className="mt-2 h-6 w-3/4" />
      <div className="flex flex-wrap gap-2">
        <Block className="h-7 w-16" /><Block className="h-7 w-24" /><Block className="h-7 w-20" />
      </div>
      <div className="grid gap-3 rounded-md border p-3">
        <Block className="h-3 w-2/3" /><Block className="h-3 w-3/4" /><Block className="h-3 w-1/2" />
      </div>
      <Block className="h-8 w-24 rounded-md" />
    </div>
  </div>
}

function EvidencePanels() {
  return <div className="grid gap-4">
    <Block className="h-9 w-44 rounded-md" />
    <div className={styles.panel}>
      <Block className="h-4 w-28" /><Block className="h-12 w-4/5 rounded-lg" />
    </div>
    <div className={styles.panel}>
      <Block className="h-4 w-36" />
      <Block className="h-12 w-full rounded-lg" /><Block className="h-12 w-full rounded-lg" />
    </div>
  </div>
}

function ResultsPanels() {
  return <div className="grid gap-4">
    <div className="grid gap-3 sm:grid-cols-3">
      {[0, 1, 2].map(item => <Block key={item} className="h-10 w-full rounded-md" />)}
    </div>
    <div className="grid gap-3 sm:grid-cols-3">
      {[0, 1, 2].map(item => <div key={item} className={styles.panel}>
        <Block className="h-4 w-28 max-w-full" /><Block className="h-7 w-16" />
      </div>)}
    </div>
    <div className={styles.panel}>
      <Block className="h-4 w-36" />
      {[0, 1, 2].map(item => <Block key={item} className="h-12 w-full rounded-lg" />)}
    </div>
  </div>
}

const layouts = { list: CourseRows, cards: CharacterCards, builder: BuilderPanels, evidence: EvidencePanels, results: ResultsPanels }

export function WorkspaceLoading({ message, layout = "list", showHeading = true }: Props) {
  const Content = layouts[layout]
  return <div data-workspace-skeleton={layout}>
    <span className="sr-only" role="status">{message}</span>
    <div className={styles.skeleton} aria-hidden="true">
      {showHeading && <div className="mb-6 flex h-10 items-center"><Block className="h-7 w-48 max-w-full" /></div>}
      <Content />
    </div>
  </div>
}

export function WorkspaceLoadingToolbar({ layout }: { layout: ToolbarLayout }) {
  return <div className={`${styles.skeleton} flex items-center gap-2`} aria-hidden="true">
    {layout === "builder" && <Block className="h-[42px] w-20 rounded-md" />}
    <Block className={`${layout === "list" ? "w-32" : "w-36"} h-[42px] rounded-md`} />
  </div>
}

export function WorkspaceLoadingPage({ layout = "list", ...props }: Props) {
  return <WorkspacePage loading toolbar={layout === "evidence" || layout === "results" ? undefined : <WorkspaceLoadingToolbar layout={layout} />}>
    <WorkspaceLoading {...props} layout={layout} />
  </WorkspacePage>
}
