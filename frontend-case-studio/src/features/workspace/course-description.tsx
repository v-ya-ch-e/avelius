"use client"

import { useEffect, useId, useRef, useState } from "react"
import { Button } from "@/components/ui/button"
import styles from "./workspace.module.css"

export function CourseDescription({ description }: { description: string }) {
  const id = useId()
  const text = useRef<HTMLParagraphElement>(null)
  const [expanded, setExpanded] = useState(false)
  const [overflowing, setOverflowing] = useState(false)

  useEffect(() => {
    const element = text.current
    if (!element) return

    const measure = () => {
      const lineHeight = Number.parseFloat(getComputedStyle(element).lineHeight)
      setOverflowing(element.scrollHeight > Math.ceil(lineHeight * 3))
    }

    const observer = new ResizeObserver(measure)
    observer.observe(element)
    document.fonts.addEventListener("loadingdone", measure)
    return () => {
      observer.disconnect()
      document.fonts.removeEventListener("loadingdone", measure)
    }
  }, [])

  return <>
    <p id={id} ref={text} className={styles.courseDescription} data-expanded={expanded}>{description}</p>
    {overflowing && <Button type="button" variant="link" size="sm" className="px-0"
      aria-controls={id} aria-expanded={expanded} onClick={() => setExpanded(value => !value)}>
      {expanded ? "Show less" : "Show more"}
    </Button>}
  </>
}
