"use client"

import { Moon, Sun } from "lucide-react"
import { useSyncExternalStore } from "react"
import { Button } from "./ui/button"

const themeKey = "avelius.studio.theme"
const themeEvent = "studio-theme-change"

export function StudioThemeScript() {
  return <script dangerouslySetInnerHTML={{ __html: `try {
    document.documentElement.classList.toggle("dark", localStorage.getItem(${JSON.stringify(themeKey)}) !== "light");
  } catch {}` }} />
}

function subscribe(onChange: () => void) {
  window.addEventListener(themeEvent, onChange)
  return () => window.removeEventListener(themeEvent, onChange)
}

function isLight() {
  return !document.documentElement.classList.contains("dark")
}

export function StudioThemeToggle({ className }: { className?: string }) {
  const light = useSyncExternalStore(subscribe, isLight, () => false)

  function toggle() {
    document.documentElement.classList.toggle("dark", light)
    try {
      localStorage.setItem(themeKey, light ? "dark" : "light")
    } catch {
      // Theme switching still works when browser storage is unavailable.
    }
    window.dispatchEvent(new Event(themeEvent))
  }

  return <Button type="button" variant="ghost" onClick={toggle} aria-pressed={light} className={className}>
    {light ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
    Light theme
  </Button>
}
