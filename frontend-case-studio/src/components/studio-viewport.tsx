"use client"

import { useEffect } from "react"

export function StudioViewport() {
  useEffect(() => {
    const viewport = window.visualViewport
    if (!viewport) return

    const compact = window.matchMedia("(max-width: 710px)")
    const root = document.documentElement
    function clear() {
      root.style.removeProperty("--studio-viewport-top")
      root.style.removeProperty("--studio-viewport-height")
      root.style.removeProperty("--studio-viewport-bottom")
    }
    function sync() {
      if (!viewport || !compact.matches || viewport.scale !== 1 || root.clientHeight - viewport.height < 2) {
        clear()
        return
      }

      // Some mobile browsers shrink only the visual viewport when the keyboard opens.
      const top = Math.max(0, viewport.offsetTop)
      const bottom = Math.max(0, root.clientHeight - top - viewport.height)
      root.style.setProperty("--studio-viewport-top", `${top}px`)
      root.style.setProperty("--studio-viewport-height", `${viewport.height}px`)
      root.style.setProperty("--studio-viewport-bottom", `${bottom}px`)
    }
    sync()
    viewport.addEventListener("resize", sync)
    viewport.addEventListener("scroll", sync)
    compact.addEventListener("change", sync)
    return () => {
      viewport.removeEventListener("resize", sync)
      viewport.removeEventListener("scroll", sync)
      compact.removeEventListener("change", sync)
      clear()
    }
  }, [])

  return null
}
