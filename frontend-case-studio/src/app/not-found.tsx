import Link from "next/link"

export default function NotFound() {
  return (
    <main className="mx-auto max-w-xl px-6 py-24">
      <h1 className="mb-4 text-3xl font-medium">Page unavailable</h1>
      <Link className="underline underline-offset-4" href="/paths/">Return to learning paths</Link>
    </main>
  )
}
