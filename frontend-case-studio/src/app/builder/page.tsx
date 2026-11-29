import { Suspense } from "react"
import { BuilderRoute } from "./builder-route"
import { WorkspaceLoadingPage } from "../workspace-loading"
export default function Page() {
  return (
    <Suspense fallback={<WorkspaceLoadingPage message="Loading course…" layout="builder" />}>
      <BuilderRoute />
    </Suspense>
  )
}
