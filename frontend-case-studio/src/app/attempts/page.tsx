import { Suspense } from "react"
import { AttemptsRoute } from "./attempts-route"
import Loading from "./loading"
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <AttemptsRoute />
    </Suspense>
  )
}
