"use client"

import { useRouter, useSearchParams } from "next/navigation"
import { Evidence } from "@/features/evidence"
import { WorkspaceShell } from "@/features/workspace"
import { useStudio } from "../studio-session"
import { Feedback } from "../workspace-entry"
export function AttemptsRoute() {
  const { workspace, api, signOut } = useStudio(),
    params = useSearchParams(),
    router = useRouter()
  const path = params.get("path"),
    step = params.get("step")
  const authorized = workspace.paths.find((p) => p.path_id === path)
  return (
    <WorkspaceShell
      location="attempts"
      displayName={workspace.display_name}
      pathId={path ?? undefined}
      pathTitle={authorized?.title}
      onSignOut={signOut}
    >
      {path && step && authorized ? (
        <Evidence
          api={api}
          pathId={path}
          stepId={step}
          publicationId={params.get("publication")}
          attemptId={params.get("attempt")}
          onSelect={(publication, attempt) => {
            const query = new URLSearchParams({ path, step, publication })
            if (attempt) query.set("attempt", attempt)
            router.push(`/attempts/?${query}`, { scroll: false })
          }}
        />
      ) : (
        <Feedback message="Select a published step to inspect its attempts." back />
      )}
    </WorkspaceShell>
  )
}
