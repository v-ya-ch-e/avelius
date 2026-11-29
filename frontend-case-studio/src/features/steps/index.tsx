"use client"

import { useEffect, useRef, useState } from "react"
import { EditorSheet } from "@/components/editor-sheet"
import { Button } from "@/components/ui/button"
import { AssignmentEditor } from "@/features/assignment"
import type { ScenarioLocation, ScenarioSection } from "@/features/assignment/model"
import { rebaseDraft, StudioError, type StudioApi } from "@/lib/api"
import { orderStepsByLesson, type Assets, type Character, type DraftView, type FieldIssue, type Step } from "@/lib/contracts"
import { StepFields } from "./fields"
import { LessonContext } from "./lesson-context"
import { asPractice, changedAssignments, conflictValue, deleteCase, discardEmptyCases, locateIssue, reconcileReassignedCaseLinks, startEdit, type PendingStepEdit } from "./model"

export type { PendingStepEdit } from "./model"

type Props = {
  api: Pick<StudioApi, "saveDraft"|"draft"|"characters">
  opened: DraftView
  stepId: string | null
  lessonId?: string
  characters: Character[]
  assets: Assets
  initialIssue?: FieldIssue
  restored?: PendingStepEdit
  initialScenario?: ScenarioLocation
  onScenarioChange?: (location: ScenarioLocation | null) => void
  returnFocus?: HTMLElement | null
  onPending?: (value: PendingStepEdit | null) => void
  onSaved: (saved:DraftView, stepId:string) => void
  onCancel: () => void
}
type Conflict = ReturnType<typeof rebaseDraft> & {latest:DraftView}
const same = (a:unknown,b:unknown) => JSON.stringify(a)===JSON.stringify(b)

function focusIssue(target: ReturnType<typeof locateIssue>) {
  const container=document.getElementById(target.focusId)
  if (!container) return
  const labelled=target.nestedLabel ? Array.from(container.querySelectorAll("label")).find(l=>l.textContent===target.nestedLabel)?.control : null
  const control = labelled ?? (container.matches("input,textarea,button,[role=combobox],[tabindex='-1']") ? container :
    container.querySelector<HTMLElement>("input[type=radio]:checked,[role=alert] button") ?? container.querySelector<HTMLElement>("input,textarea,button,summary"))
  for (let parent = control?.parentElement; parent; parent = parent.parentElement) {
    if (parent instanceof HTMLDetailsElement) parent.open = true
  }
  control?.focus()
}

export function StepEditor({api,opened,stepId,lessonId,characters,assets,initialIssue,restored,initialScenario,onScenarioChange,
  onPending,onCancel,onSaved,returnFocus}: Props) {
  const matchingRestore = restored?.opened.path_id === opened.path_id && (!stepId || restored.stepId === stepId) ? restored : undefined
  const [initial] = useState(()=>matchingRestore ?? startEdit(opened,stepId,lessonId))
  const [edit,setEdit] = useState(initial)
  const [focusTarget,setFocusTarget] = useState(()=>initialIssue ? locateIssue(initialIssue,initial.pending,initial.stepId) : null)
  const [editingId,setEditingId] = useState(focusTarget?.stepId ?? initialScenario?.stepId ?? initial.stepId)
  const [scenarioSection,setScenarioSection] = useState<ScenarioSection | null>(focusTarget?.section ?? initialScenario?.section ?? null)
  function showScenario(section: ScenarioSection | null, id = editingId) {
    setScenarioSection(section)
    onScenarioChange?.(section ? { section, stepId: id === edit.stepId ? undefined : id } : null)
  }
  function changeScenario(section: ScenarioSection | null) {
    if (!section) {
      const cleaned = discardEmptyCases(edit)
      if (cleaned !== edit) updateDraft(cleaned)
    }
    showScenario(section)
  }
  useEffect(()=>{
    if (!focusTarget) return
    const frame = requestAnimationFrame(()=>focusIssue(focusTarget))
    return ()=>cancelAnimationFrame(frame)
  },[focusTarget])
  const [latestCharacters,setLatestCharacters] = useState(characters)
  const [busy,setBusy] = useState(false)
  const [message,setMessage] = useState("")
  const [issues,setIssues] = useState<FieldIssue[]>(initialIssue ? [initialIssue] : [])
  const [conflict,setConflict] = useState<Conflict|null>(null)
  const [assignmentReview,setAssignmentReview] = useState(false)
  const lifetime = useRef<AbortController | null>(null)
  const inFlight=useRef(false)
  useEffect(()=>{
    const controller=new AbortController()
    lifetime.current=controller
    return ()=>controller.abort()
  },[])

  const {pending}=edit
  const step=pending.steps.find(s=>s.id === editingId)
  const character=latestCharacters.find(row=>row.id===step?.character_id)
  const lessonIndex=pending.lessons.findIndex(lesson=>lesson.id === step?.lesson_id)
  const lesson=pending.lessons[lessonIndex]
  const otherExam=pending.steps.find(s=>s.id!==editingId && s.mode==="exam")
  const persisted=edit.opened.draft.steps.some(s=>s.id===edit.stepId)
  const dirty=matchingRestore!==undefined || (!persisted ? !same(initial.pending,pending) : !same(edit.opened.draft,pending))
  const changed=changedAssignments(pending,latestCharacters)

  function remember(next:PendingStepEdit) {
    setEdit(next);onPending?.(next)
  }
  function updateDraft(next: PendingStepEdit) {
    setMessage("");setIssues([])
    remember(next)
  }
  function update(row:Step, cases=pending.cases) {
    const newExam = row.mode === "exam" && step?.mode !== "exam"
    if (newExam) row = {...row, lesson_id: pending.lessons.at(-1)!.id}
    const steps = pending.steps.map(s => newExam && s.id === otherExam?.id ? asPractice(s) : s)
    const edited = row.lesson_id !== step?.lesson_id
      ? [...steps.filter(s => s.id !== row.id), row]
      : steps.map(s => s.id === row.id ? row : s)
    const next = { ...edit, pending: orderStepsByLesson({ ...pending, cases, steps: edited }) }
    if (row.case_id !== step?.case_id && !next.reassignedStepIds?.includes(row.id)) {
      next.reassignedStepIds = [...(next.reassignedStepIds ?? []), row.id]
    }
    updateDraft(next)
  }
  function abandon() {
    onPending?.(null);onCancel()
  }
  async function inspectHead({ opened, pending }: PendingStepEdit) {
    const [latest, catalogue] = await Promise.all([
      api.draft(opened.path_id,lifetime.current?.signal),api.characters(lifetime.current?.signal),
    ])
    if (lifetime.current?.signal.aborted) return
    setLatestCharacters(catalogue)
    if (latest.draft_revision!==opened.draft_revision) {
      setConflict({...rebaseDraft(opened,pending,latest),latest})
      setMessage("The draft changed while this editor was open. Review the saved revision before reapplying your edits.")
    } else if (changedAssignments(pending,catalogue).length) {
      setAssignmentReview(true);setMessage("A referenced character changed. Review every affected step.")
    } else {
      setMessage("The assignment changed. Reload the course and review its current version.")
    }
  }

  async function save() {
    if (inFlight.current || conflict || !step) return
    if (pending.steps.filter((item) => item.mode === "exam").length > 1) {
      setMessage("The draft now has two exams. Review the saved course and choose one final exam.");return
    }
    if (changed.length) {
      setAssignmentReview(true);setMessage("Review the new character revisions before saving.");return
    }
    inFlight.current=true;setBusy(true);setIssues([]);setMessage("")
    const cleaned = discardEmptyCases(edit)
    remember(cleaned)
    const submitted = { ...cleaned, pending: reconcileReassignedCaseLinks(cleaned) }
    try {
      const acknowledged=await api.saveDraft(submitted.opened,submitted.pending,lifetime.current?.signal)
      if (lifetime.current?.signal.aborted) return
      onPending?.(null);onSaved(acknowledged,edit.stepId)
    } catch (reason) {
      if (lifetime.current?.signal.aborted) return
      if (reason instanceof StudioError && reason.status===409) {
        try { await inspectHead(submitted) } catch (error) {
          setMessage(error instanceof StudioError ? error.message : "The current draft could not be compared. Check the entries and save again.")
        }
      } else {
        setMessage(reason instanceof StudioError ? reason.message : "The draft could not be saved. Your edits are still here.")
        setIssues(reason instanceof StudioError ? reason.fields : [])
      }
    } finally {inFlight.current=false;setBusy(false)}
  }
  function acceptCharacters() {
    const revisions=new Map(changed.map(row=>[row.step.id,row.current.revision]))
    remember({...edit,pending:{...pending,steps:pending.steps.map(s=>revisions.has(s.id)?{...s,character_revision:revisions.get(s.id)!}:s)}})
    setAssignmentReview(false);setMessage("")
  }
  function applyReviewedChanges(value:Conflict) {
    if (!value.draft.steps.some(s=>s.id===edit.stepId)) {
      onPending?.(null);onSaved(value.latest,value.latest.draft.steps[0]?.id??edit.stepId);return
    }
    remember({...edit,opened:value.latest,pending:value.draft})
    setEditingId(edit.stepId);setConflict(null);setIssues([]);setMessage("Review the reapplied entries, then save.")
  }
  function navigateIssue(issue:FieldIssue) {
    const target=locateIssue(issue,pending,editingId)
    setEditingId(target.stepId)
    showScenario(target.section, target.stepId)
    setFocusTarget(target)
  }
  const saveLabel=step?.mode==="exam"?"Save exam":"Save step"
  return <EditorSheet title={step?.mode==="exam"?"Edit exam":persisted?"Edit practice step":"Add practice step"}
    saveLabel={saveLabel} dirty={dirty} busy={busy} onSave={save} onCancel={abandon} returnFocus={returnFocus}
    context={lesson && <LessonContext key={lesson.id} lesson={lesson} number={lessonIndex + 1} activeStepId={editingId}
      characters={latestCharacters} steps={pending.steps.filter(item=>item.lesson_id===lesson.id && item.title.trim())} />}>
    <div className="grid gap-5">
      {message && <p role="alert" className="rounded-lg border p-3">{message}</p>}
      {issues.length>0 && <ul aria-label="Fields to review" className="grid gap-2">{issues.map((issue,index)=><li key={index}>
        <button type="button" className="text-left underline" onClick={()=>navigateIssue(issue)}>{locateIssue(issue,pending,editingId).label} · {issue.message}</button>
      </li>)}</ul>}
      {conflict && <div className="grid gap-2 rounded-lg border bg-secondary p-4">
        <p>Opened revision {edit.opened.draft_revision} · saved revision {conflict.latest.draft_revision}</p>
        {conflict.conflicts.length===0 ? <p>Your edits can be reapplied to the new revision.</p> :
          <ul>{conflict.conflicts.map(path=><li className="mb-3 break-words" key={path}><strong>{path.split("/").at(-1)?.replaceAll("_"," ")}</strong>
            <p>Saved · {conflictValue(conflict.latest.draft,path)}</p><p>Your edit · {conflictValue(pending,path)}</p></li>)}</ul>}
        <div className="flex flex-wrap gap-2"><Button type="button" onClick={()=>applyReviewedChanges(conflict)}>Reapply my edits</Button>
          <Button type="button" variant="outline" onClick={()=>{onPending?.(null);onSaved(conflict.latest,conflict.latest.draft.steps.find(s=>s.id===edit.stepId)?.id??conflict.latest.draft.steps[0]?.id??edit.stepId)}}>Use saved draft</Button></div>
      </div>}
      {assignmentReview && changed.length>0 && <div className="grid gap-2 rounded-lg border bg-secondary p-4">
        <h3>Updated character assignments</h3><ul>{changed.map(({step:s,current:c})=><li key={s.id}>
          {s.title} · {c.name} · revision {s.character_revision} → {c.revision} · {s.difficulty_override ? `step override: ${s.difficulty_override}` : `new character default: ${c.default_difficulty}`}
        </li>)}</ul><Button type="button" onClick={acceptCharacters}>Accept character updates</Button>
      </div>}
      {step ? <fieldset disabled={busy || Boolean(conflict)} className="grid min-w-0 gap-5">
        <StepFields key={step.id} step={step} otherExam={otherExam?.title} characters={latestCharacters} assets={assets} onChange={update} />
        <AssignmentEditor key={`assignment-${step.id}`} step={step} cases={pending.cases}
          character={character}
          voiceLabel={assets.voices.find(voice=>voice.key===character?.voice_key)?.label}
          sharedCount={pending.steps.filter(row=>row.case_id && row.case_id===step.case_id).length}
          section={scenarioSection} onSectionChange={changeScenario}
          onDeleteCase={id => updateDraft({...edit,pending:deleteCase(pending,id)})}
          disabled={busy || Boolean(conflict)} onChange={update} />
      </fieldset> : <p role="alert">This step is no longer in the opened draft.</p>}
    </div>
  </EditorSheet>
}
