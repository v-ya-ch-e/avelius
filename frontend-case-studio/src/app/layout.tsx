import type { Metadata, Viewport } from "next"
import type { ReactNode } from "react"
import { StudioViewport } from "@/components/studio-viewport"
import { StudioSession } from "./studio-session"
import { StudioThemeScript } from "@/components/studio-theme"
import "./globals.css"

export const metadata: Metadata = {
  title: "Case Studio · doubleU",
  icons: { icon: "/design/mark.svg", apple: "/design/app-icon.png" },
  description: "Educator workspace for doubleU medical interview practice.",
}

export const viewport: Viewport = { interactiveWidget: "resizes-content" }

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <head><StudioThemeScript /></head>
      <body>
        <StudioViewport />
        <StudioSession>{children}</StudioSession>
      </body>
    </html>
  )
}
