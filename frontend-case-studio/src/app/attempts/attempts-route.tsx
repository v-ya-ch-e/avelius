"use client"

import { useRouter, useSearchParams } from "next/navigation"
import { Evidence } from "@/features/evidence"
import { builderHref } from "@/features/workspace"
import { CourseBreadcrumb } from "@/features/workspace/course-breadcrumb"
import { StudioWorkspace } from "../studio-workspace"
import { useStudio } from "../studio-session"
import { Feedback, ReturnToCourses } from "../workspace-entry"
import { WorkspaceLoading } from "../workspace-loading"
export function AttemptsRoute() {
  const { workspace, api } = useStudio(),
    params = useSearchParams(),
    router = useRouter()
  const path = params.get("path"),
    step = params.get("step")
  const authorized = workspace.paths.find((p) => p.path_id === path)
  if (path && !authorized) return <ReturnToCourses />
  return (
    <StudioWorkspace
      location="attempts"
      breadcrumbs={<CourseBreadcrumb items={[
        { label: "Courses", href: "/paths/" },
        ...(authorized ? [{ label: authorized.title, href: builderHref(authorized.path_id, step) }] : []),
        { label: "Attempt evidence" },
      ]} />}
    >
      {path && step && authorized ? (
        <Evidence
          api={api}
          pathId={path}
          stepId={step}
          publicationId={params.get("publication")}
          attemptId={params.get("attempt")}
          loading={<WorkspaceLoading message="Loading evidence…" layout="evidence" showHeading={false} />}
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
