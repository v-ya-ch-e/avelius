"use client"

import { useRef, useState, type FormEvent } from "react"
import { Ellipsis } from "lucide-react"
import { DropdownMenu } from "radix-ui"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { orderStepsByLesson, type Character, type DraftView, type Lesson, type PathDraft, type Step } from "@/lib/contracts"
import { Chip, WorkspaceIcon } from "./shared"
import styles from "./workspace.module.css"
import lessonStyles from "./lessons.module.css"

type Props = {
  saved: DraftView
  characters: Character[]
  selectedStepId: string | null
  onSelect: (id: string) => void
  onAdd: (lessonId: string) => void
  onEdit: (step: Step) => void
  onSave: (draft: PathDraft, expectedRevision: number, notice: string) => Promise<void>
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

export function CourseBuilder({ saved, characters, selectedStepId, onSelect, onAdd, onEdit, onSave, busy }: Props) {
  const [moving, setMoving] = useState(false)
  const [failed, setFailed] = useState<{ stepId: string; revision: number; by: -1 | 1 } | null>(null)
  const [lessonEditor, setLessonEditor] = useState<{ id: string | null; title: string } | null>(null)
  const [lessonOpen, setLessonOpen] = useState(false)
  const [lessonError, setLessonError] = useState("")
  const inFlight = useRef(false)
  const rowRefs = useRef(new Map<string, HTMLButtonElement>())
  const { steps, lessons } = saved.draft
  const index = Math.max(0, steps.findIndex(s => s.id === selectedStepId))
  const selected = steps[index]
  const activeLesson = lessons.find(lesson => lesson.id === selected?.lesson_id)
  const activeAssignment = selected && assignment(selected, characters)
  const locked = busy || moving || Boolean(lessonEditor)
  const canMove = (by: -1 | 1) => selected?.mode === "practice" && steps[index + by]?.mode === "practice"
    && steps[index + by].lesson_id === selected.lesson_id

  async function move(by: -1 | 1) {
    if (locked || inFlight.current || !canMove(by)) return
    if (selectedStepId !== selected.id) onSelect(selected.id)
    const order = [...steps]
    const next = index + by
    order[index] = steps[next]
    order[next] = selected
    inFlight.current = true
    setMoving(true)
    setFailed(null)
    try {
      await onSave({ ...saved.draft, steps: order }, saved.draft_revision, "Step moved.")
    } catch {
      setFailed({ stepId: selected.id, revision: saved.draft_revision, by })
    } finally {
      inFlight.current = false
      setMoving(false)
      requestAnimationFrame(() => rowRefs.current.get(selected.id)?.focus())
    }
  }

  function saveLessons(updated: Lesson[], notice: string) {
    return onSave(orderStepsByLesson({ ...saved.draft, lessons: updated }), saved.draft_revision, notice)
  }

  function openLesson(lesson?: Lesson) {
    setLessonError("")
    setLessonEditor(lesson ?? { id: null, title: "" })
    setLessonOpen(true)
  }

  async function submitLesson(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !lessonEditor?.title.trim()) return
    const title = lessonEditor.title.trim()
    const updated = [...lessons]
    if (lessonEditor.id) {
      const current = updated.findIndex(lesson => lesson.id === lessonEditor.id)
      if (current < 0) {
        setLessonError("This lesson was removed. Close the editor and refresh the draft.")
        return
      }
      updated[current] = { id: lessonEditor.id, title }
    } else {
      const exam = steps.find(step => step.mode === "exam")
      const examLesson = updated.findIndex(lesson => lesson.id === exam?.lesson_id)
      updated.splice(examLesson < 0 ? updated.length : examLesson, 0, { id: crypto.randomUUID(), title })
    }
    try {
      await saveLessons(updated, lessonEditor.id ? "Lesson saved." : "Lesson added.")
      setLessonOpen(false)
    } catch (error) {
      setLessonError(error instanceof Error ? error.message : "Could not save the lesson.")
    }
  }

  function moveLesson(index: number, by: -1 | 1) {
    const updated = [...lessons]
    const [lesson] = updated.splice(index, 1)
    updated.splice(index + by, 0, lesson)
    void saveLessons(updated, "Lesson moved.").catch(() => {})
  }

  return <section aria-labelledby="builder-title">
    <h1 id="builder-title" className={styles.pageTitle}>{saved.draft.title}</h1>
    <div className={styles.builder}>
      <Card className={styles.builderPanel}>
        <CardHeader className={styles.stepHeader}>
          <h2>Lessons</h2>
          <Button id="add-lesson" size="sm" variant="outline" onClick={() => openLesson()} disabled={locked || lessons.length >= 32}>
            <WorkspaceIcon name="plus" />Add lesson
          </Button>
        </CardHeader>
        <CardContent id="course-lessons" className={lessonStyles.list}>
          {!lessons.length && <p className={styles.examNote}>Add a lesson to start organizing steps.</p>}
          {lessons.map((lesson, lessonIndex) => {
            const members = steps.filter(step => step.lesson_id === lesson.id)
            return <section key={lesson.id} className={lessonStyles.lesson} aria-labelledby={`lesson-${lesson.id}`}>
              <div className={lessonStyles.header}>
                <div>
                  <h3 id={`lesson-${lesson.id}`}>{lessonIndex + 1}. {lesson.title}</h3>
                  <p>{members.length} {members.length === 1 ? "step" : "steps"}</p>
                </div>
                <div className={lessonStyles.actions}>
                  <Button id={`add-step-${lesson.id}`} size="sm" variant="outline" onClick={() => onAdd(lesson.id)}
                    disabled={locked || steps.length >= 32} aria-label={`Add step to ${lesson.title}`}>
                    <WorkspaceIcon name="plus" />Add step
                  </Button>
                  <DropdownMenu.Root>
                    <DropdownMenu.Trigger asChild>
                      <Button id={`manage-lesson-${lesson.id}`} size="icon" variant="ghost" disabled={locked}
                        aria-label={`Manage lesson ${lessonIndex + 1}, ${lesson.title}`}>
                        <Ellipsis aria-hidden="true" />
                      </Button>
                    </DropdownMenu.Trigger>
                    <DropdownMenu.Portal>
                      <DropdownMenu.Content align="end" sideOffset={4} className={lessonStyles.menu}>
                        <DropdownMenu.Item onSelect={() => openLesson(lesson)}>Edit lesson</DropdownMenu.Item>
                        <DropdownMenu.Item disabled={lessonIndex === 0} onSelect={() => moveLesson(lessonIndex, -1)}>Move lesson earlier</DropdownMenu.Item>
                        <DropdownMenu.Item disabled={lessonIndex === lessons.length - 1} onSelect={() => moveLesson(lessonIndex, 1)}>Move lesson later</DropdownMenu.Item>
                        <DropdownMenu.Item disabled={members.length !== 0} onSelect={() =>
                          void saveLessons(lessons.filter(item => item.id !== lesson.id), "Lesson removed.").catch(() => {})
                        }>Remove empty lesson</DropdownMenu.Item>
                      </DropdownMenu.Content>
                    </DropdownMenu.Portal>
                  </DropdownMenu.Root>
                </div>
              </div>
              {members.length > 0 && <ol className={styles.steps}>
                {members.map((step, order) => <li key={step.id}>
                  <Button type="button" variant="outline" className={styles.stepRow} ref={node => {
                    if (node) rowRefs.current.set(step.id, node)
                    else rowRefs.current.delete(step.id)
                  }} aria-disabled={locked || undefined} aria-pressed={step.id === selected?.id}
                    onClick={() => { if (!locked) onSelect(step.id) }}>
                    <span aria-hidden="true" className={styles.ordinal} data-exam={step.mode === "exam"}>{step.mode === "practice" ? order + 1 : "E"}</span>
                    <span className={styles.stepText}>
                      <strong>{step.title}</strong>
                      <small><WorkspaceIcon name="person-small" />{assignment(step, characters).patient}</small>
                    </span>
                    <Chip icon={step.mode === "practice" ? "student" : "exam-small"} mint={step.mode === "exam"}>{step.mode === "practice" ? "Practice" : "Exam"}</Chip>
                    <WorkspaceIcon name="chevron-small" />
                  </Button>
                </li>)}
              </ol>}
            </section>
          })}
        </CardContent>
      </Card>
      <Card className={styles.builderPanel}>
        <CardHeader className={styles.stepHeader}>
          <h2>Step details</h2>
        </CardHeader>
        <CardContent className={styles.inspector}>
          {selected && activeAssignment ? <>
            <div key={selected.id} className={styles.stepOverview} data-studio-enter>
              <h3>{selected.title}</h3>
              {activeLesson && <p className={styles.examNote}>{activeLesson.title}</p>}
              <div className={styles.metadata}>
                <Chip mint={selected.mode === "exam"}>{selected.mode === "practice" ? "Practice" : "Exam"}</Chip>
                <Chip icon="person">{activeAssignment.patient}</Chip>
                <Chip icon="difficulty">{activeAssignment.level}</Chip>
                {selected.topic.trim() && selected.topic.trim() !== selected.title.trim() && <Chip icon="topic">{selected.topic}</Chip>}
              </div>
            </div>
            <div key={`objectives-${selected.id}`} className={styles.objectives} data-studio-enter>
              <h4><WorkspaceIcon name="objectives" />{selected.mode === "practice" ? "Practice objectives" : "Exam grading criteria"}</h4>
              {selected.objectives.length ? <ul>{selected.objectives.map(objective =>
                <li key={objective.id}>{selected.mode === "practice" ? objective.public_focus : objective.demonstrated}</li>)}</ul>
                : <p>{selected.mode === "practice" ? "No objectives assigned." : "No grading criteria assigned."}</p>}
            </div>
            <div className={styles.stepActions}>
              <Button size="sm" onClick={() => onEdit(selected)} disabled={locked}><WorkspaceIcon name="edit" />{selected.mode === "practice" ? "Edit step" : "Edit exam"}</Button>
              {selected.mode === "practice" && <>
                <Button size="sm" variant="outline" disabled={locked || !canMove(-1)} onClick={() => void move(-1)}><WorkspaceIcon name="up" />Move earlier</Button>
                <Button size="sm" variant="outline" disabled={locked || !canMove(1)} onClick={() => void move(1)}><WorkspaceIcon name="down" />Move later</Button>
              </>}
            </div>
            <p className={styles.examNote}>The published course ends with the final exam.</p>
            {failed?.stepId === selected.id && failed.revision === saved.draft_revision &&
              <div role="alert" className={styles.notice}>
                The move could not be confirmed. Showing the saved order.
                <Button size="sm" variant="outline" disabled={locked} onClick={() => void move(failed.by)}>Retry move</Button>
              </div>}
          </> : <p>Select or add a step to inspect its assignment.</p>}
        </CardContent>
      </Card>
    </div>
    {lessonEditor && <Dialog open={lessonOpen} onOpenChange={open => { if (!busy) setLessonOpen(open) }}>
      <DialogContent showCloseButton={!busy} onCloseAutoFocus={event => {
        event.preventDefault()
        const triggerId = lessonEditor.id ? `manage-lesson-${lessonEditor.id}` : "add-lesson"
        setLessonEditor(null)
        requestAnimationFrame(() => document.getElementById(triggerId)?.focus())
      }}>
        <DialogHeader>
          <DialogTitle>{lessonEditor.id ? "Edit lesson" : "Add lesson"}</DialogTitle>
          <DialogDescription>Give the lesson a name learners will see in their course.</DialogDescription>
        </DialogHeader>
        <form className="grid gap-4" onSubmit={event => void submitLesson(event)}>
          <div className="grid gap-2">
            <Label htmlFor="lesson-title">Lesson title</Label>
            <Input id="lesson-title" required maxLength={160} disabled={busy} value={lessonEditor.title}
              onChange={event => setLessonEditor({ ...lessonEditor, title: event.target.value })} />
          </div>
          {lessonError && <p role="alert" className="text-sm text-destructive">{lessonError}</p>}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={busy} onClick={() => setLessonOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={busy || !lessonEditor.title.trim()}>{busy ? "Saving…" : "Save lesson"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>}
  </section>
}
