"use client"

import { useEffect, useRef, useState, type PointerEvent, type RefObject } from "react"
import type { PathDraft } from "@/lib/contracts"
import { originalPosition, samePosition, sortPositions, type SortItem, type SortPosition } from "./reorder"

type Point = { x: number; y: number }
type ActiveMove = { item: SortItem; position: SortPosition | null; point?: Point }
type PointerMove = { item: SortItem; pointerId: number; start: Point; point: Point }

function pointOf(event: PointerEvent<HTMLButtonElement>): Point {
  return { x: event.clientX, y: event.clientY }
}

function insertionIndex(rows: HTMLElement[], y: number) {
  const index = rows.findIndex(row => {
    const bounds = row.getBoundingClientRect()
    return y < bounds.top + bounds.height / 2
  })
  return index < 0 ? rows.length : index
}

function positionAt(list: HTMLDivElement | null, item: SortItem, { x, y }: Point): SortPosition | null {
  if (!list) return null
  const bounds = list.getBoundingClientRect()
  if (x < bounds.left || x > bounds.right || y < bounds.top - 8 || y > bounds.bottom + 8) return null

  const lessons = [...list.querySelectorAll<HTMLElement>("[data-sort-lesson]")]
  if (item.kind === "lesson") {
    const rows = lessons.filter(row => row.dataset.sortLesson !== item.id)
      .map(row => row.querySelector<HTMLElement>("[data-sort-anchor]") ?? row)
    return { lessonId: null, index: insertionIndex(rows, y) }
  }

  const lesson = lessons.find(row => row.getBoundingClientRect().bottom >= y) ?? lessons.at(-1)
  if (!lesson) return null
  const rows = [...lesson.querySelectorAll<HTMLElement>("[data-sort-step]")]
    .filter(row => row.dataset.sortStep !== item.id)
  return { lessonId: lesson.dataset.sortLesson!, index: insertionIndex(rows, y) }
}

export function useCourseSort(listRef: RefObject<HTMLDivElement | null>, draft: PathDraft, disabled: boolean,
  onMove: (item: SortItem, position: SortPosition) => Promise<string>) {
  const pointerRef = useRef<PointerMove | null>(null)
  const frame = useRef(0)
  const [active, setActive] = useState<ActiveMove | null>(null)
  const [feedback, setFeedback] = useState("")

  useEffect(() => () => cancelAnimationFrame(frame.current), [])

  function stopPointer() {
    pointerRef.current = null
    cancelAnimationFrame(frame.current)
    frame.current = 0
  }

  function updatePointer() {
    const pointer = pointerRef.current
    if (!pointer) return
    const { item, point } = pointer
    const edge = 58
    if (point.y < edge) window.scrollBy(0, -14)
    if (point.y > window.innerHeight - edge) window.scrollBy(0, 14)
    const position = positionAt(listRef.current, item, point)
    setActive(previous => previous?.point === point && samePosition(previous.position, position)
      ? previous : { item, position, point })
    frame.current = requestAnimationFrame(updatePointer)
  }

  function finish(item: SortItem, position: SortPosition | null) {
    stopPointer()
    setActive(null)
    if (disabled || !position || samePosition(originalPosition(draft, item), position)) {
      setFeedback("Order unchanged.")
      return
    }
    setFeedback("Saving new order…")
    void onMove(item, position).then(setFeedback)
  }

  function cancel() {
    stopPointer()
    setActive(null)
    setFeedback("Move canceled.")
  }

  function handle(item: SortItem) {
    const grabbed = active?.item.id === item.id && active?.item.kind === item.kind
    const keyboard = grabbed && !active?.point ? active : null
    return {
      id: `reorder-${item.kind}-${item.id}`,
      disabled: disabled || (Boolean(active) && !grabbed),
      "aria-pressed": Boolean(keyboard),
      "aria-describedby": "course-sort-instructions",
      "data-grabbed": grabbed || undefined,
      onClick(event: React.MouseEvent<HTMLButtonElement>) {
        if (event.detail !== 0 || disabled) return
        if (keyboard) finish(item, keyboard.position)
        else if (!active) {
          setFeedback("")
          setActive({ item, position: originalPosition(draft, item) })
        }
      },
      onKeyDown(event: React.KeyboardEvent<HTMLButtonElement>) {
        if (grabbed && event.key === "Escape") {
          event.preventDefault()
          cancel()
          return
        }
        if (!keyboard || (event.key !== "ArrowUp" && event.key !== "ArrowDown")) return
        event.preventDefault()
        const positions = sortPositions(draft, item)
        const i = positions.findIndex(position => samePosition(position, keyboard.position))
        const next = positions[i + (event.key === "ArrowUp" ? -1 : 1)]
        if (next) {
          setActive({ item, position: next })
          const lessonRows = [...(listRef.current?.querySelectorAll<HTMLElement>("[data-sort-lesson]") ?? [])]
          const destination = item.kind === "lesson"
            ? lessonRows.filter(row => row.dataset.sortLesson !== item.id)[next.index] ?? lessonRows.at(-1)
            : lessonRows.find(row => row.dataset.sortLesson === next.lessonId)
          destination?.scrollIntoView({ block: "nearest" })
        }
      },
      onBlur() { if (keyboard) cancel() },
      onPointerDown(event: PointerEvent<HTMLButtonElement>) {
        if (disabled || active || !event.isPrimary || event.button !== 0) return
        const point = pointOf(event)
        pointerRef.current = { item, pointerId: event.pointerId, start: point, point }
        event.currentTarget.setPointerCapture(event.pointerId)
      },
      onPointerMove(event: PointerEvent<HTMLButtonElement>) {
        const pointer = pointerRef.current
        if (!pointer || pointer.pointerId !== event.pointerId) return
        pointer.point = pointOf(event)
        if (!frame.current && Math.hypot(pointer.point.x - pointer.start.x, pointer.point.y - pointer.start.y) >= 5) {
          setFeedback("")
          updatePointer()
        }
      },
      onPointerUp(event: PointerEvent<HTMLButtonElement>) {
        const pointer = pointerRef.current
        if (!pointer || pointer.pointerId !== event.pointerId) return
        if (frame.current) finish(item, positionAt(listRef.current, item, pointOf(event)))
        else stopPointer()
      },
      onPointerCancel(event: PointerEvent<HTMLButtonElement>) {
        if (pointerRef.current?.pointerId === event.pointerId) cancel()
      },
      onLostPointerCapture(event: PointerEvent<HTMLButtonElement>) {
        if (pointerRef.current?.pointerId === event.pointerId) cancel()
      },
    }
  }

  const hint = active?.position
    ? active.item.kind === "lesson" ? `Lesson position ${active.position.index + 1} of ${draft.lessons.length}.`
      : `Step position ${active.position.index + 1} in ${draft.lessons.find(lesson => lesson.id === active.position?.lessonId)?.title}.`
    : active ? "Move over the course to choose a position." : feedback

  return { active, handle, hint }
}
