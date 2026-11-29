"use client"

import Link from "next/link"
import { ArrowLeft } from "lucide-react"
import { Button } from "@/components/ui/button"
import { useRouter, useSearchParams } from "next/navigation"
import { Evidence } from "@/features/evidence"
import { builderHref } from "@/features/workspace"
import { StudioWorkspace } from "../studio-workspace"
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
    <StudioWorkspace
      location="attempts"
      displayName={workspace.display_name}
      toolbar={authorized && path && <Button asChild variant="outline">
        <Link href={builderHref(path, step)}><ArrowLeft aria-hidden="true" />Back to course</Link>
      </Button>}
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
    </StudioWorkspace>
  )
}
