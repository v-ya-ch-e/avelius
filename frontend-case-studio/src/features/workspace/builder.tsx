"use client"

import { useRef, useState } from "react"
import { Button } from "@/components/ui/button"
import type { Character, DraftView, Step } from "@/lib/contracts"
import { Chip, WorkspaceIcon } from "./shared"
import styles from "./workspace.module.css"

type Props = {
  saved: DraftView
  characters: Character[]
  selectedStepId: string | null
  onSelect: (id: string) => void
  onAdd: () => void
  onEdit: (step: Step) => void
  onReorder: (order: string[], expectedRevision: number) => Promise<void>
  onAttempts?: (step: Step) => void
  busy?: boolean
}

function assignment(step: Step, characters: Character[]) {
  const exact = characters.find(c => c.id === step.character_id && c.revision === step.character_revision)
  const difficulty = step.difficulty_override || exact?.default_difficulty
  return {
    patient: exact?.name ?? (step.character_id ? "Character revision unavailable" : "Choose a character"),
    level: difficulty ? difficulty[0].toUpperCase() + difficulty.slice(1) : "Difficulty unavailable",
  }
}

export function PathBuilder({ saved, characters, selectedStepId, onSelect, onAdd, onEdit, onReorder, onAttempts, busy }: Props) {
  const [stepsOpen, setStepsOpen] = useState(true)
  const [detailsOpen, setDetailsOpen] = useState(true)
  const [moving, setMoving] = useState(false)
  const [failed, setFailed] = useState<{ stepId: string; revision: number; by: -1 | 1 } | null>(null)
  const inFlight = useRef(false)
  const rowRefs = useRef(new Map<string, HTMLButtonElement>())
  const steps = saved.draft.steps
  const index = Math.max(0, steps.findIndex(s => s.id === selectedStepId))
  const selected = steps[index]
  const activeAssignment = selected && assignment(selected, characters)
  const locked = busy || moving
  const canMove = (by: -1 | 1) => selected?.mode === "practice" && steps[index + by]?.mode === "practice"

  async function move(by: -1 | 1) {
    if (locked || inFlight.current || !canMove(by)) return
    if (selectedStepId !== selected.id) onSelect(selected.id)
    const order = steps.map(s => s.id)
    const next = index + by
    order[index] = steps[next].id
    order[next] = selected.id
    inFlight.current = true
    setMoving(true)
    setFailed(null)
    try {
      await onReorder(order, saved.draft_revision)
    } catch {
      setFailed({ stepId: selected.id, revision: saved.draft_revision, by })
    } finally {
      inFlight.current = false
      setMoving(false)
      requestAnimationFrame(() => rowRefs.current.get(selected.id)?.focus())
    }
  }

  return <section aria-labelledby="builder-title">
    <h1 id="builder-title" className={styles.pageTitle}>{saved.draft.title}</h1>
    <div className={styles.builder}>
      <section className={styles.stepPanel}>
        <div className={styles.stepHeader}>
          <h2><button type="button" onClick={() => setStepsOpen(!stepsOpen)} aria-expanded={stepsOpen} aria-controls="path-step-list">Path steps</button></h2>
          <Button size="sm" variant="secondary" onClick={onAdd} disabled={locked}><WorkspaceIcon name="plus" />Add practice step</Button>
        </div>
        <ol hidden={!stepsOpen} className={styles.steps} id="path-step-list">
          {steps.map((step, order) => <li key={step.id}>
            <button type="button" className={styles.stepRow} ref={node => {
              if (node) rowRefs.current.set(step.id, node)
              else rowRefs.current.delete(step.id)
            }} aria-disabled={locked || undefined} aria-pressed={step.id === selected.id} onClick={() => { if (!locked) onSelect(step.id) }}>
              <span aria-hidden="true" className={styles.ordinal} data-exam={step.mode === "exam"}>{step.mode === "practice" ? order + 1 : "E"}</span>
              <span className={styles.stepText}>
                <strong>{step.title}</strong>
                <small><WorkspaceIcon name="person-small" />{assignment(step, characters).patient}</small>
              </span>
              <Chip icon={step.mode === "practice" ? "student" : "exam-small"} mint={step.mode === "exam"}>{step.mode === "practice" ? "Practice" : "Exam"}</Chip>
              <WorkspaceIcon name="chevron-small" />
            </button>
          </li>)}
        </ol>
      </section>
      <section className={styles.inspector}>
        <h2><button type="button" aria-expanded={detailsOpen} aria-controls="step-inspector" onClick={() => setDetailsOpen(!detailsOpen)}>Step details</button></h2>
        <div hidden={!detailsOpen} id="step-inspector">
          {selected && activeAssignment ? <>
            <Chip mint={selected.mode === "exam"}>{selected.mode === "practice" ? "Practice" : "Exam"}</Chip>
            <h3>{selected.title}</h3>
            <div className={styles.metadata}>
              <Chip icon="topic">{selected.topic}</Chip><Chip icon="person">{activeAssignment.patient}</Chip><Chip icon="difficulty">{activeAssignment.level}</Chip>
            </div>
            <div className={styles.objectives}>
              <h4><WorkspaceIcon name="objectives" />{selected.mode === "practice" ? "Practice objectives" : "Exam grading criteria"}</h4>
              {selected.objectives.length ? <ul>{selected.objectives.map(objective =>
                <li key={objective.id}>{selected.mode === "practice" ? objective.public_focus : objective.demonstrated}</li>)}</ul>
                : <p>{selected.mode === "practice" ? "No objectives assigned." : "No grading criteria assigned."}</p>}
            </div>
            <div className={styles.stepActions}>
              <Button size="sm" onClick={() => onEdit(selected)} disabled={locked}><WorkspaceIcon name="edit" />{selected.mode === "practice" ? "Edit step" : "Edit exam"}</Button>
              {selected.mode === "practice" && <>
                <Button size="sm" variant="secondary" disabled={locked || !canMove(-1)} onClick={() => void move(-1)}><WorkspaceIcon name="up" />Move earlier</Button>
                <Button size="sm" variant="secondary" disabled={locked || !canMove(1)} onClick={() => void move(1)}><WorkspaceIcon name="down" />Move later</Button>
              </>}
            </div>
            <p className={styles.examNote}>The exam stays last.</p>
            {onAttempts && <Button size="sm" variant="outline" onClick={() => onAttempts(selected)}>View attempts</Button>}
            {failed?.stepId === selected.id && failed.revision === saved.draft_revision &&
              <div role="alert" className={styles.notice}>
                The move could not be confirmed. Showing the saved order.
                <Button size="sm" variant="outline" disabled={locked} onClick={() => void move(failed.by)}>Retry move</Button>
              </div>}
          </> : <p>Select or add a step to inspect its assignment.</p>}
        </div>
      </section>
    </div>
  </section>
}
