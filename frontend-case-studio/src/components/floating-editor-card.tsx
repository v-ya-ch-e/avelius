"use client"

import { useLayoutEffect, useRef, type ReactNode } from "react"
import { cn } from "@/lib/utils"
import styles from "./floating-editor-card.module.css"

export function FloatingEditorCard({ sourceId, className, children }: {
  sourceId: string
  className?: string
  children: ReactNode
}) {
  const slotRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const slot = slotRef.current
    const source = document.getElementById(sourceId)
    const sheet = slot?.closest<HTMLElement>("[data-slot=sheet-content]")
    if (!slot || !source || !sheet) return

    const measure = () => {
      const origin = source.getBoundingClientRect()
      const floating = getComputedStyle(slot).position === "absolute"
      const visible = origin.height > 0 && origin.bottom > 0 && origin.top < window.innerHeight
      if (!floating || !visible) {
        slot.removeAttribute("style")
        delete source.dataset.editorCardLifted
        return
      }

      // The slot moves with the sheet. Subtract that translation to start at the source card.
      const transform = getComputedStyle(sheet).transform
      const slideX = transform === "none" ? 0 : new DOMMatrixReadOnly(transform).m41
      const destination = slot.getBoundingClientRect()
      const entering = sheet.getAnimations().some(animation =>
        animation instanceof CSSAnimation && animation.animationName === "studio-sheet-in" && animation.playState === "running")
      slot.style.setProperty("--editor-card-from-x", `${origin.left - destination.left + slideX}px`)
      slot.style.setProperty("--editor-card-from-y", `${Math.max(0, origin.top) - destination.top}px`)
      slot.style.setProperty("--editor-card-entry-offset", entering ? `${sheet.offsetWidth}px` : "0px")
      slot.style.setProperty("--editor-card-exit-offset", `${sheet.offsetWidth}px`)
      source.dataset.editorCardLifted = ""
    }

    measure()
    window.addEventListener("resize", measure)
    return () => {
      window.removeEventListener("resize", measure)
      delete source.dataset.editorCardLifted
    }
  }, [sourceId])

  return <div ref={slotRef} className={cn(styles.slot, className)}>
    <div className={styles.card}>{children}</div>
  </div>
}
