import { BookOpen } from "lucide-react"
import type { Lesson, Step } from "@/lib/contracts"
import styles from "./lesson-context.module.css"

type Props = { lesson: Lesson; number: number; steps: Step[]; activeStepId: string }

export function LessonContext({ lesson, number, steps, activeStepId }: Props) {
  const firstVisible = Math.max(0, steps.findIndex(step => step.id === activeStepId) - 2)
  const visibleSteps = steps.slice(firstVisible, firstVisible + 3)
  return (
    <section className={styles.card} id="step-lesson-context" aria-labelledby="step-lesson-title" tabIndex={-1}>
      <div className={styles.header}>
        <span className={styles.icon}><BookOpen size={20} aria-hidden="true" /></span>
        <div className={styles.heading}>
          <p className={styles.caption}>Lesson {number}</p>
          <h3 className={styles.title} id="step-lesson-title">{lesson.title}</h3>
        </div>
      </div>
      {lesson.description?.trim() && <p className={styles.description}>{lesson.description}</p>}
      <ol className={styles.steps}>
        {visibleSteps.map((step, index) => (
          <li key={step.id} className={styles.step} aria-current={step.id === activeStepId ? "true" : undefined}>
            <span className={styles.marker} data-exam={step.mode === "exam" || undefined} aria-hidden="true">
              {step.mode === "exam" ? "E" : firstVisible + index + 1}
            </span>
            <span className={styles.stepTitle}>
              {step.mode === "exam" && <span className="sr-only">Exam · </span>}
              {step.title.trim() || (step.mode === "exam" ? "Untitled exam" : "Untitled step")}
            </span>
          </li>
        ))}
        {steps.length > visibleSteps.length && <li className={styles.more}>+{steps.length - visibleSteps.length} more</li>}
      </ol>
    </section>
  )
}
