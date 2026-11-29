import { FloatingEditorCard } from "@/components/floating-editor-card"
import type { Character, Lesson, Step } from "@/lib/contracts"
import { LessonHeading, LessonStepContent } from "@/features/workspace/lesson-rows"
import lessonStyles from "@/features/workspace/lessons.module.css"
import rowStyles from "@/features/workspace/workspace.module.css"
import styles from "./lesson-context.module.css"

type Props = { lesson: Lesson; number: number; steps: Step[]; activeStepId: string; characters: Character[] }

export function LessonContext({ lesson, number, steps, activeStepId, characters }: Props) {
  return (
    <FloatingEditorCard sourceId={`lesson-card-${lesson.id}`}>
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
    </FloatingEditorCard>
  )
}
