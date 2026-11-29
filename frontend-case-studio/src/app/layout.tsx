import type { Metadata } from "next"
import type { ReactNode } from "react"
import { StudioSession } from "./studio-session"
import { StudioThemeScript } from "@/components/studio-theme"
import "./globals.css"

export const metadata: Metadata = {
  title: "Case Studio · Avelius",
  icons: { icon: "/design/mark.svg", apple: "/design/app-icon.png" },
  description: "Educator workspace for Avelius medical interview practice.",
}

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <head><StudioThemeScript /></head>
      <body>
        <StudioSession>{children}</StudioSession>
      </body>
    </html>
  )
}
