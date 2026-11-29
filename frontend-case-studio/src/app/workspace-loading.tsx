import Image from "next/image"
import { WorkspacePage } from "@/features/workspace/shell"

type Props = { message: string; layout?: "list" | "cards" | "builder" }

export function StudioStartup() {
  return <main className="grid min-h-dvh place-items-center px-5" data-studio-startup>
    <div className="flex w-full max-w-sm flex-col items-center gap-5 rounded-3xl border bg-card p-9 text-center shadow-sm"
      role="status">
      <Image src="/workspace/sponsor.svg" alt="Avelios" width={127} height={21} className="h-auto" data-studio-wordmark />
      <span className="studio-loading-spinner size-7" aria-hidden="true" />
      <span className="text-sm text-muted-foreground">Opening Case Studio…</span>
    </div>
  </main>
}

export function WorkspaceLoading({ message, layout = "list" }: Props) {
  return <div className="studio-workspace-loading grid gap-5">
    <div className="flex items-center gap-2.5 text-sm text-muted-foreground" role="status">
      <span className="studio-loading-spinner size-4" aria-hidden="true" />{message}
    </div>
    <div className="studio-loading-skeleton" data-layout={layout} aria-hidden="true">
      {(layout === "builder" ? [0, 1] : [0, 1, 2]).map(item => (
        <div key={item} className="studio-loading-card">
          <span /><span />
        </div>
      ))}
    </div>
  </div>
}

export function WorkspaceLoadingPage(props: Props) {
  return <WorkspacePage loading><WorkspaceLoading {...props} /></WorkspacePage>
}
