import { Suspense } from "react"
import { BuilderRoute } from "./builder-route"
export default function Page() {
  return (
    <Suspense fallback={<p role="status">Loading workspace…</p>}>
      <BuilderRoute />
    </Suspense>
  )
}
