import { Suspense } from "react"
import { AttemptsRoute } from "./attempts-route"
export default function Page() {
  return (
    <Suspense fallback={<p role="status">Loading evidence…</p>}>
      <AttemptsRoute />
    </Suspense>
  )
}
