"use client"

import { useEffect, useId, useRef, useState, type CSSProperties } from "react"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

export function ExpandableDescription({ description, lines, className }: {
  description: string
  lines: number
  className?: string
}) {
  const id = useId()
  const text = useRef<HTMLParagraphElement>(null)
  const [expanded, setExpanded] = useState(false)
  const [overflowing, setOverflowing] = useState(false)

  useEffect(() => {
    const element = text.current
    if (!element) return

    const measure = () => {
      const lineHeight = Number.parseFloat(getComputedStyle(element).lineHeight)
      setOverflowing(element.scrollHeight > Math.ceil(lineHeight * lines))
    }

    const observer = new ResizeObserver(measure)
    observer.observe(element)
    document.fonts.addEventListener("loadingdone", measure)
    return () => {
      observer.disconnect()
      document.fonts.removeEventListener("loadingdone", measure)
    }
  }, [description, lines])

  return <>
    <p id={id} ref={text} data-expanded={expanded} style={{ "--description-lines": lines } as CSSProperties}
      className={cn("leading-normal wrap-anywhere whitespace-pre-wrap text-muted-foreground data-[expanded=false]:line-clamp-(--description-lines)", className)}>
      {description}
    </p>
    {overflowing && <Button type="button" variant="link" size="sm" className="px-0"
      aria-controls={id} aria-expanded={expanded} onClick={() => setExpanded(value => !value)}>
      {expanded ? "Show less" : "Show more"}
    </Button>}
  </>
}
