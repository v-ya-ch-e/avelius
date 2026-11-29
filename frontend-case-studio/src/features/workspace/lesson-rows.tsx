import type { ReactNode } from "react"
import { Portrait } from "@/features/characters/portraits"
import type { Character, Step } from "@/lib/contracts"
import { Chip, WorkspaceIcon } from "./shared"
import styles from "./workspace.module.css"

export function stepAssignment(step: Step, characters: Character[]) {
  const exact = characters.find(character => character.id === step.character_id && character.revision === step.character_revision)
  const difficulty = step.difficulty_override || exact?.default_difficulty
  return {
    character: exact,
    patient: exact?.name ?? (step.character_id ? "Character revision unavailable" : "Choose a character"),
    difficulty,
    level: difficulty ? difficulty[0].toUpperCase() + difficulty.slice(1) : "Difficulty unavailable",
  }
}

export function LessonHeading({ id, title, count }: { id: string; title: ReactNode; count: number }) {
  return <div className="min-w-0">
    <h3 id={id}>{title}</h3>
    <p>{count} {count === 1 ? "step" : "steps"}</p>
  </div>
}

export function StepModeChip({ mode }: { mode: Step["mode"] }) {
  const exam = mode === "exam"
  return <Chip icon={exam ? "exam-small" : "student"} mint={exam}>{exam ? "Exam" : "Practice"}</Chip>
}

export function LessonStepContent({ step, order, characters }: { step: Step; order: number; characters: Character[] }) {
  const exam = step.mode === "exam"
  const { character, patient } = stepAssignment(step, characters)
  return <>
    <span aria-hidden="true" className={styles.ordinal} data-exam={exam}>{exam ? "E" : order}</span>
    <span className={styles.stepText}>
      <strong>{step.title}</strong>
      <small>
        {character ? <span className={styles.stepAvatar}>
          <Portrait name={patient} portraitKey={character.portrait_key} size={18} decorative />
        </span> : <WorkspaceIcon name="person-small" />}
        {patient}
      </small>
    </span>
    <StepModeChip mode={step.mode} />
  </>
}
