import { Suspense } from "react"
import { ResultsRoute } from "./results-route"
import Loading from "./loading"

export const metadata = { title: "Student results · Case Studio" }

export default function Page() {
  return <Suspense fallback={<Loading />}><ResultsRoute /></Suspense>
}
