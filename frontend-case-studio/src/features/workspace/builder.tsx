"use client"

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react"
import { createPortal } from "react-dom"
import { Ellipsis, GripVertical } from "lucide-react"
import { DropdownMenu } from "radix-ui"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { Sheet, SheetBody, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Portrait } from "@/features/characters/portraits"
import { orderStepsByLesson, type Character, type DraftView, type Lesson, type PathDraft, type Step } from "@/lib/contracts"
import { builderHref, Chip, WorkspaceIcon, WorkspaceLink } from "./shared"
import { LessonEditor } from "./lesson-editor"
import { LessonHeading, LessonStepContent, StepModeChip, stepAssignment } from "./lesson-rows"
import { ExpandableDescription } from "./expandable-description"
import { originalPosition, reorderDraft, samePosition, type SortItem, type SortPosition } from "./reorder"
import { useCourseSort } from "./use-course-sort"
import styles from "./workspace.module.css"
import lessonStyles from "./lessons.module.css"

type Props = {
  saved: DraftView
  characters: Character[]
  selectedLessonId: string | null
  selectedStepId: string | null
  onSelect: (id: string) => void
  onAdd: (lessonId: string) => void
  onEdit: (step: Step) => void
  onAttempts?: (step: Step) => void
  onSave: (draft: PathDraft, expectedRevision: number, notice: string) => Promise<void>
  onRefreshDraft: () => Promise<DraftView>
  busy?: boolean
}

const compactBuilder = "(max-width: 710px)"
function subscribeToWidth(onChange: () => void) {
  const query = window.matchMedia(compactBuilder)
  query.addEventListener("change", onChange)
  return () => query.removeEventListener("change", onChange)
}

type Details = { stepId?: string; lessonId: string; opener: HTMLElement; open: boolean }

export function CourseBuilder({ saved, characters, selectedLessonId, selectedStepId, onSelect, onAdd, onEdit,
  onAttempts, onSave, onRefreshDraft, busy }: Props) {
  const [pendingMove, setPendingMove] = useState<PathDraft | null>(null)
  const [lessonEditor, setLessonEditor] = useState<{ opened: DraftView; lessonId?: string } | null>(null)
  const [details, setDetails] = useState<Details | null>(null)
  const compact = useSyncExternalStore(subscribeToWidth, () => window.matchMedia(compactBuilder).matches, () => false)
  const afterDetails = useRef<(() => void) | null>(null)
  const detailsTitle = useRef<HTMLHeadingElement>(null)
  const inFlight = useRef(false)
  const listRef = useRef<HTMLDivElement>(null)
  const { steps, lessons } = pendingMove ?? saved.draft
  const selected = steps.find(step => step.id === selectedStepId)
  const inspectorStep = compact && details ? steps.find(step => step.id === details.stepId) : selected
  const inspectorLesson = lessons.find(lesson => lesson.id === (compact && details ? details.lessonId : inspectorStep?.lesson_id ?? selectedLessonId))
  const inspectorAssignment = inspectorStep && stepAssignment(inspectorStep, characters)
  const busyEditing = Boolean(busy || pendingMove || lessonEditor)
  async function move(item: SortItem, destination: SortPosition) {
    if (busyEditing || inFlight.current) return "Order unchanged."
    const draft = reorderDraft(saved.draft, item, destination)
    if (!draft) return "Order unchanged."
    inFlight.current = true
    setPendingMove(draft)
    const notice = item.kind === "lesson" ? "Lesson moved." : "Step moved."
    try {
      await onSave(draft, saved.draft_revision, notice)
      return ""
    } catch {
      return "Showing the last confirmed order."
    } finally {
      inFlight.current = false
      setPendingMove(null)
      requestAnimationFrame(() => document.getElementById(`reorder-${item.kind}-${item.id}`)?.focus({ preventScroll: true }))
    }
  }

  const { active, handle, hint } = useCourseSort(listRef, saved.draft, busyEditing, move)
  const locked = busyEditing || Boolean(active)
  const position = active?.position && !samePosition(active.position, originalPosition(saved.draft, active.item))
    ? active.position : null
  const nextLesson = active?.item.kind === "lesson" && position
    ? lessons.filter(lesson => lesson.id !== active.item.id)[position.index] : undefined
  const movingTitle = active?.item.kind === "lesson" ? lessons.find(lesson => lesson.id === active.item.id)?.title
    : steps.find(step => step.id === active?.item.id)?.title

  function saveLessons(updated: Lesson[], notice: string) {
    return onSave(orderStepsByLesson({ ...saved.draft, lessons: updated }), saved.draft_revision, notice)
  }

  function openLesson(lesson?: Lesson) {
    setLessonEditor({ opened: saved, lessonId: lesson?.id })
  }

  const closeDetails = useCallback(() => {
    setDetails(current => current && { ...current, open: false })
  }, [])
  const detailsOpen = details?.open
  useEffect(() => {
    if (!detailsOpen) return
    window.addEventListener("popstate", closeDetails)
    return () => window.removeEventListener("popstate", closeDetails)
  }, [closeDetails, detailsOpen])

  function finishClosingDetails(event: Event) {
    event.preventDefault()
    setDetails(null)
    details?.opener.focus({ preventScroll: true })
    const action = afterDetails.current
    afterDetails.current = null
    action?.()
  }

  function runStepAction(action: () => void) {
    if (compact && details) {
      afterDetails.current = action
      closeDetails()
    } else action()
  }

  const inspectorTitle = inspectorLesson && !inspectorStep ? "Lesson details" : "Step details"
  const inspector = inspectorStep && inspectorAssignment ? <>
    <div key={inspectorStep.id} className={styles.stepOverviewHeader} data-studio-enter>
      <div className={styles.stepOverview}>
        <h3>{inspectorStep.title}</h3>
        {inspectorLesson && <p className={styles.examNote}>{inspectorLesson.title}</p>}
        <div className={styles.metadata}>
          <StepModeChip mode={inspectorStep.mode} />
          {!inspectorAssignment.character && <Chip icon="person">{inspectorAssignment.patient}</Chip>}
          <Chip icon="difficulty" className={inspectorAssignment.difficulty && styles[inspectorAssignment.difficulty]}>
            {inspectorAssignment.level}
          </Chip>
        </div>
      </div>
      {inspectorAssignment.character && <div className={styles.stepPatient}>
        <span className={styles.stepAvatar}>
          <Portrait name={inspectorAssignment.patient} portraitKey={inspectorAssignment.character.portrait_key} size={64} decorative />
        </span>
        <span>{inspectorAssignment.patient}</span>
      </div>}
    </div>
    <div key={`objectives-${inspectorStep.id}`} className={styles.objectives} data-studio-enter>
      <h4><WorkspaceIcon name="objectives" />{inspectorStep.mode === "practice" ? "Practice objectives" : "Exam grading criteria"}</h4>
      {inspectorStep.objectives.length ? <ul>{inspectorStep.objectives.map(objective =>
        <li key={objective.id}>{inspectorStep.mode === "practice" ? objective.public_focus : objective.demonstrated}</li>)}</ul>
        : <p>{inspectorStep.mode === "practice" ? "No objectives assigned." : "No grading criteria assigned."}</p>}
    </div>
    <div className={styles.stepActions}>
      <Button size="sm" onClick={() => runStepAction(() => onEdit(inspectorStep))}
        disabled={locked}><WorkspaceIcon name="edit" />{inspectorStep.mode === "practice" ? "Edit step" : "Edit exam"}</Button>
      {onAttempts && <Button size="sm" variant="outline" disabled={locked}
        onClick={() => runStepAction(() => onAttempts(inspectorStep))}>View attempts</Button>}
    </div>
  </> : inspectorLesson ? (
    <div key={inspectorLesson.id} className={styles.stepOverview} data-studio-enter>
      <h3>{inspectorLesson.title}</h3>
      {inspectorLesson.description && <p className="whitespace-pre-wrap wrap-anywhere text-muted-foreground">{inspectorLesson.description}</p>}
      <p className={styles.examNote}>Select a step in this lesson to inspect its assignment.</p>
    </div>
  ) : <p>Select or add a step to inspect its assignment.</p>

  return <section aria-labelledby="builder-title">
    <div className={styles.builder}>
      <Card className={`${styles.builderPanel} border-0 shadow-none`}>
        <CardHeader className={styles.stepHeader}>
          <h2>Lessons</h2>
          <Button id="add-lesson" size="sm" variant="outline" onClick={() => openLesson()} disabled={locked || lessons.length >= 32}>
            <WorkspaceIcon name="plus" />Add lesson
          </Button>
        </CardHeader>
        <CardContent id="course-lessons" className={lessonStyles.list} ref={listRef}
          data-drop-end={active?.item.kind === "lesson" && position && !nextLesson ? true : undefined}>
          <span id="course-sort-instructions" className="sr-only">
            Drag to reorder. With the keyboard, press Space or Enter to pick up, use the arrow keys to choose a position,
            and press Space or Enter to drop. Escape cancels.
          </span>
          <span role="status" className="sr-only">{hint}</span>
          {!lessons.length && <p className={styles.examNote}>Add a lesson to start organizing steps.</p>}
          {lessons.map((lesson, lessonIndex) => {
            const members = steps.filter(step => step.lesson_id === lesson.id)
            const canReorderStep = lessons.length > 1 || members.filter(row => row.mode === "practice").length > 1
            const isDestination = active?.item.kind === "step" && position?.lessonId === lesson.id
            const practice = isDestination ? members.filter(step => step.mode === "practice" && step.id !== active.item.id) : []
            const nextStep = isDestination ? practice[position.index] ?? members.find(step => step.mode === "exam") : undefined
            return <section key={lesson.id} className={lessonStyles.lesson} aria-labelledby={`lesson-${lesson.id}`}
              id={`lesson-card-${lesson.id}`} data-sort-lesson={lesson.id} data-drop-before={nextLesson?.id === lesson.id || undefined}
              data-drag-source={active?.item.kind === "lesson" && active.item.id === lesson.id || undefined}>
              <div className={lessonStyles.header} data-sort-anchor
                data-selected={selectedLessonId === lesson.id && !selected || undefined}>
                <div className={lessonStyles.lessonTitle}>
                  {lessons.length > 1 && <Button type="button" variant="ghost" size="icon" className={lessonStyles.handle}
                    title="Reorder lesson" aria-label={`Reorder lesson: ${lesson.title}`} {...handle({ kind: "lesson", id: lesson.id })}>
                    <GripVertical aria-hidden="true" />
                  </Button>}
                  <LessonHeading id={`lesson-${lesson.id}`} count={members.length} title={
                    <WorkspaceLink href={builderHref(saved.path_id, null, lesson.id)} allowNavigation={() => !locked}
                      scroll={compact ? false : undefined} aria-haspopup={compact ? "dialog" : undefined}
                      onNavigate={compact ? () => {
                        const opener = document.getElementById(`lesson-${lesson.id}`)?.querySelector("a")
                        if (opener) setDetails({ lessonId: lesson.id, opener, open: true })
                      } : undefined}
                      aria-current={selectedLessonId === lesson.id && !selected ? "location" : undefined}
                      className="rounded-sm underline-offset-4 hover:underline">
                      {lessonIndex + 1}. {lesson.title}
                    </WorkspaceLink>
                  } />
                </div>
                <div className={lessonStyles.actions}>
                  <Button id={`add-step-${lesson.id}`} size="sm" variant="ghost" onClick={() => onAdd(lesson.id)}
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
                        <DropdownMenu.Item disabled={members.length !== 0} onSelect={() =>
                          void saveLessons(lessons.filter(item => item.id !== lesson.id), "Lesson removed.").catch(() => {})
                        }>Remove empty lesson</DropdownMenu.Item>
                      </DropdownMenu.Content>
                    </DropdownMenu.Portal>
                  </DropdownMenu.Root>
                </div>
              </div>
              {lesson.description && <div className={lessonStyles.descriptionBlock}>
                <ExpandableDescription key={lesson.description} description={lesson.description} lines={2} className="text-sm" />
              </div>}
              {(members.length > 0 || isDestination) && <ol className={lessonStyles.stepList}
                data-drop-end={isDestination && !nextStep || undefined}>
                {members.map((step, order) => <li key={step.id} className={lessonStyles.step}
                  data-sort-step={step.mode === "practice" ? step.id : undefined}
                  data-selected={step.id === selected?.id || undefined}
                  data-drop-before={nextStep?.id === step.id || undefined}
                  data-drag-source={active?.item.kind === "step" && active.item.id === step.id || undefined}>
                  {step.mode === "practice" && canReorderStep &&
                    <Button type="button" variant="ghost" size="icon" className={lessonStyles.handle}
                      title="Reorder practice step" aria-label={`Reorder step: ${step.title}`} {...handle({ kind: "step", id: step.id })}>
                      <GripVertical aria-hidden="true" />
                    </Button>}
                  <Button type="button" variant="ghost" className={styles.stepRow}
                    aria-disabled={locked || undefined} aria-pressed={step.id === selected?.id}
                    aria-haspopup={compact || step.id === selected?.id ? "dialog" : undefined}
                    onClick={event => {
                      if (locked) return
                      if (compact) {
                        if (step.id !== selected?.id) onSelect(step.id)
                        setDetails({ stepId: step.id, lessonId: lesson.id, opener: event.currentTarget, open: true })
                      } else if (step.id === selected?.id) onEdit(step)
                      else onSelect(step.id)
                    }}>
                    <LessonStepContent step={step} order={order + 1} characters={characters} />
                    <WorkspaceIcon name="chevron-small" />
                  </Button>
                </li>)}
              </ol>}
            </section>
          })}
        </CardContent>
      </Card>
      {!compact && <Card className={`${styles.builderPanel} ${styles.desktopInspector} border-0 shadow-none`}>
        <CardHeader className={styles.stepHeader}>
          <h2>{inspectorTitle}</h2>
        </CardHeader>
        <CardContent className={styles.inspector}>{inspector}</CardContent>
      </Card>}
    </div>
    {compact && details && <Sheet open={details.open} onOpenChange={open => { if (!open) closeDetails() }}>
      <SheetContent side="bottom" aria-describedby={undefined} onCloseAutoFocus={finishClosingDetails}
        onOpenAutoFocus={event => {
          event.preventDefault()
          detailsTitle.current?.focus({ preventScroll: true })
        }}>
        <SheetHeader><SheetTitle ref={detailsTitle} tabIndex={-1}>{inspectorTitle}</SheetTitle></SheetHeader>
        <SheetBody className={styles.inspector}>{inspector}</SheetBody>
      </SheetContent>
    </Sheet>}
    {lessonEditor && <LessonEditor {...lessonEditor} characters={characters} onSave={onSave}
      onRefreshDraft={onRefreshDraft} onClose={() => setLessonEditor(null)} />}
    {active?.point && movingTitle && createPortal(<div className={lessonStyles.dragGhost} aria-hidden="true"
      style={{ transform: `translate3d(${Math.max(12, Math.min(active.point.x + 14, window.innerWidth - 292))}px, ${Math.min(active.point.y + 14, window.innerHeight - 58)}px, 0)` }}>
      <GripVertical size={16} />{movingTitle}
    </div>, document.body)}
  </section>
}
