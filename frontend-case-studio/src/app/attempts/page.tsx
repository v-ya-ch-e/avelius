import { Suspense } from "react"
import { AttemptsRoute } from "./attempts-route"
import { WorkspaceLoadingPage } from "../workspace-loading"
export default function Page() {
  return (
    <Suspense fallback={<WorkspaceLoadingPage message="Loading evidence…" />}>
      <AttemptsRoute />
    </Suspense>
  )
}
