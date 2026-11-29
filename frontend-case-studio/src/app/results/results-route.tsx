"use client"

import { StudentResults } from "@/features/results"
import { useStudio } from "../studio-session"
import { StudioWorkspace } from "../studio-workspace"

export function ResultsRoute() {
  const { api, workspace } = useStudio()
  return <StudioWorkspace location="results"><StudentResults api={api} workspace={workspace} /></StudioWorkspace>
}
