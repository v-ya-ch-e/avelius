"use client"

import { Moon, Sun } from "lucide-react"
import { useId, useSyncExternalStore } from "react"
import { cn } from "@/lib/utils"
import styles from "./studio-theme.module.css"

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
  const group = useId()
  const light = useSyncExternalStore(subscribe, isLight, () => false)

  function selectTheme(theme: "dark" | "light") {
    document.documentElement.classList.toggle("dark", theme === "dark")
    try {
      localStorage.setItem(themeKey, theme)
    } catch {
      // Theme switching still works when browser storage is unavailable.
    }
    window.dispatchEvent(new Event(themeEvent))
  }

  return <div role="radiogroup" aria-label="Appearance" className={cn(styles.switch, className)}>
    <span className={styles.thumb} aria-hidden="true" />
    <label className={styles.option} data-theme="dark" title="Dark theme">
      <input type="radio" name={group} aria-label="Dark theme" className="sr-only" checked={!light}
        onChange={() => selectTheme("dark")} />
      <Moon aria-hidden="true" size={16} />
    </label>
    <label className={styles.option} data-theme="light" title="Light theme">
      <input type="radio" name={group} aria-label="Light theme" className="sr-only" checked={light}
        onChange={() => selectTheme("light")} />
      <Sun aria-hidden="true" size={18} />
    </label>
  </div>
}
