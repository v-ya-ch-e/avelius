"use client"

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react"
import { createPortal } from "react-dom"
import { CircleCheck, Info, TriangleAlert, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import styles from "./studio-notifications.module.css"

const icons = { success: CircleCheck, error: TriangleAlert, info: Info }
type Announce = (text: string, urgent: boolean) => void
type Announcement = { text: string; id: number }
const NotificationContext = createContext<{ viewport: HTMLDivElement | null; announce: Announce } | null>(null)

export function StudioNotifications({ children }: { children: ReactNode }) {
  const [viewport, setViewport] = useState<HTMLDivElement | null>(null)
  const [status, setStatus] = useState<Announcement>()
  const [alert, setAlert] = useState<Announcement>()
  const sequence = useRef(0)
  const announce = useCallback<Announce>((text, urgent) => {
    const announcement = { text, id: ++sequence.current }
    if (urgent) setAlert(announcement)
    else setStatus(announcement)
  }, [])
  const context = useMemo(() => ({ viewport, announce }), [viewport, announce])

  useEffect(() => {
    function focusNotifications(event: KeyboardEvent) {
      if (event.code !== "F8" || event.defaultPrevented) return
      if (event.target instanceof Element && event.target.closest("[role=dialog], [role=alertdialog], [role=menu], [role=listbox]")) return
      const firstAction = viewport?.querySelector<HTMLElement>('[data-state="open"] button:not(:disabled)')
      if (!firstAction) return
      event.preventDefault()
      firstAction.focus({ preventScroll: true })
    }
    window.addEventListener("keydown", focusNotifications)
    return () => window.removeEventListener("keydown", focusNotifications)
  }, [viewport])

  return <NotificationContext.Provider value={context}>
    <div ref={setViewport} role="region" aria-label="Notifications (F8)" className={styles.viewport} />
    <span role="status" className="sr-only">{status && <span key={status.id}>{status.text}</span>}</span>
    <span role="alert" className="sr-only">{alert && <span key={alert.id}>{alert.text}</span>}</span>
    {children}
  </NotificationContext.Provider>
}

export function StudioNotification({ message, kind = "success", detail, action }: {
  message: string
  kind?: keyof typeof icons
  detail?: string
  action?: ReactNode
}) {
  const { viewport, announce } = useContext(NotificationContext) ?? {}
  const [state, setState] = useState<"open" | "closing" | "removed">("open")
  const [hovered, setHovered] = useState(false)
  const [focused, setFocused] = useState(false)
  const previousFocus = useRef<HTMLElement | null>(null)
  const bannerRef = useRef<HTMLDivElement>(null)
  const open = state === "open"
  const Icon = icons[kind]

  const dismiss = useCallback(() => {
    if (bannerRef.current?.contains(document.activeElement)) {
      const previous = previousFocus.current
      const target = previous?.isConnected ? previous : document.querySelector<HTMLElement>("main")
      target?.focus({ preventScroll: true })
    }
    setState(window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "removed" : "closing")
  }, [])

  useEffect(() => {
    if (viewport) announce?.(detail ? `${message} ${detail}` : message, kind === "error")
  }, [viewport, announce, message, detail, kind])

  useEffect(() => {
    if (!viewport || !open || kind !== "success" || hovered || focused) return
    const timer = window.setTimeout(dismiss, 5000)
    return () => window.clearTimeout(timer)
  }, [viewport, open, kind, hovered, focused, dismiss])

  if (!viewport || state === "removed") return null
  return createPortal(<div ref={bannerRef} className={styles.banner} data-kind={kind} data-state={state} inert={!open}
    onMouseEnter={() => setHovered(true)} onMouseLeave={() => setHovered(false)}
    onFocus={(event) => {
      if (event.currentTarget.contains(event.relatedTarget)) return
      previousFocus.current = event.relatedTarget instanceof HTMLElement ? event.relatedTarget : null
      setFocused(true)
    }}
    onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false) }}
    onKeyDown={(event) => {
      if (event.key !== "Escape") return
      event.preventDefault()
      dismiss()
    }}
    onAnimationEnd={(event) => {
      if (!open && event.target === event.currentTarget) setState("removed")
    }}>
    <span className={styles.icon} aria-hidden="true"><Icon size={17} /></span>
    <div className={styles.body}>
      <p className={styles.title}>{message}</p>
      {detail && <p className={styles.detail}>{detail}</p>}
      {action && <div className={styles.action}>{action}</div>}
    </div>
    <Button variant="ghost" size="icon-sm" aria-label="Dismiss notification" onClick={dismiss}><X aria-hidden="true" /></Button>
  </div>, viewport)
}
