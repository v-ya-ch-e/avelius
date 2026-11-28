import type { Metadata } from "next"
import type { ReactNode } from "react"
import "./globals.css"

export const metadata: Metadata = {
  title: "Case Studio · Avelius",
  description: "Educator workspace for Avelius medical interview practice.",
}

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return <html lang="en" className="dark"><body>{children}</body></html>
}
