"use client"

import { useLayoutEffect, useRef } from "react"
import type { Character, Lesson, Step } from "@/lib/contracts"
import { LessonHeading, LessonStepContent } from "@/features/workspace/lesson-rows"
import lessonStyles from "@/features/workspace/lessons.module.css"
import rowStyles from "@/features/workspace/workspace.module.css"
import styles from "./lesson-context.module.css"

type Props = { lesson: Lesson; number: number; steps: Step[]; activeStepId: string; characters: Character[] }

export function LessonContext({ lesson, number, steps, activeStepId, characters }: Props) {
  const slotRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const slot = slotRef.current
    const source = document.getElementById(`lesson-${lesson.id}`)?.closest<HTMLElement>("[data-sort-lesson]")
    const sheet = slot?.closest<HTMLElement>("[data-slot=sheet-content]")
    if (!slot || !source || !sheet) return

    const measure = () => {
      const origin = source.getBoundingClientRect()
      const floating = getComputedStyle(slot).position === "absolute"
      const visible = origin.height > 0 && origin.bottom > 0 && origin.top < window.innerHeight
      if (!floating || !visible) {
        slot.removeAttribute("style")
        delete source.dataset.lessonLifted
        return
      }

      // The slot rides inside the moving sheet. Subtract the sheet's translation
      // so the card's first and last positions use the viewport's coordinates.
      const transform = getComputedStyle(sheet).transform
      const slideX = transform === "none" ? 0 : new DOMMatrixReadOnly(transform).m41
      const destination = slot.getBoundingClientRect()
      const entering = sheet.getAnimations().some(animation =>
        animation instanceof CSSAnimation && animation.animationName === "studio-sheet-in" && animation.playState === "running")
      slot.style.setProperty("--lesson-from-x", `${origin.left - destination.left + slideX}px`)
      slot.style.setProperty("--lesson-from-y", `${Math.max(0, origin.top) - destination.top}px`)
      slot.style.setProperty("--lesson-entry-offset", entering ? `${sheet.offsetWidth}px` : "0px")
      slot.style.setProperty("--lesson-exit-offset", `${sheet.offsetWidth}px`)
      source.dataset.lessonLifted = ""
    }

    measure()
    window.addEventListener("resize", measure)
    return () => {
      window.removeEventListener("resize", measure)
      delete source.dataset.lessonLifted
    }
  }, [lesson.id])

  return (
    <div ref={slotRef} className={styles.slot}>
      <section className={styles.card} id="step-lesson-context" aria-labelledby="step-lesson-title" tabIndex={-1}>
        <div className={lessonStyles.header}>
          <LessonHeading id="step-lesson-title" title={`${number}. ${lesson.title}`} count={steps.length} />
        </div>
        {lesson.description?.trim() && <p className={lessonStyles.description}>{lesson.description}</p>}
        {steps.length > 0 && <ol className={lessonStyles.stepList} role="list">
          {steps.map((step, index) => (
            <li key={step.id} className={`${lessonStyles.step} ${styles.step}`}
              data-selected={step.id === activeStepId || undefined} aria-current={step.id === activeStepId ? "true" : undefined}>
              <div className={`${rowStyles.stepRow} ${styles.row}`}>
                <LessonStepContent step={step} order={index + 1} characters={characters} />
              </div>
            </li>
          ))}
        </ol>}
      </section>
    </div>
  )
}
