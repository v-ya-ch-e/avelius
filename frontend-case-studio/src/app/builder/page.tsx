import { Suspense } from "react"
import { BuilderRoute } from "./builder-route"
import Loading from "./loading"
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <BuilderRoute />
    </Suspense>
  )
}
