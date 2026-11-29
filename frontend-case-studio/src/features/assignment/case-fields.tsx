import { Plus, Trash2 } from "lucide-react"
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { SelectField } from "@/components/ui/select-field"
import { Portrait } from "@/features/characters/portraits"
import type { CaseSource, Character, Step } from "@/lib/contracts"
import { focusAfterEdit, ScenarioField, ScenarioItem } from "./editor-ui"
import { defaultConversationTask, newCase } from "./model"
import styles from "./scenario.module.css"

export function LearnerBriefFields({
  step, current, cases, sharedCount, disabled, onChange, onDeleteCase,
}: {
  step: Step
  current?: CaseSource
  cases: CaseSource[]
  sharedCount: number
  disabled: boolean
  onChange: (step: Step, cases: CaseSource[]) => void
  onDeleteCase: (id: string) => void
}) {
  const exam = step.mode === "exam"
  function createCase() {
    const created = newCase()
    onChange({ ...step, case_id: created.id }, [...cases, created])
    focusAfterEdit("assignment-public_situation")
  }

  return <div className={styles.split}>
    <div className={styles.card}>
      <div className={styles.casePicker}>
        <div className={styles.field}>
          <label htmlFor="assignment-case_id" className={styles.fieldLabel}>Authored case</label>
          <SelectField
            id="assignment-case_id" disabled={disabled} value={step.case_id ?? ""}
            options={[{ value: "", label: "No case selected" }, ...cases.map((c, index) => ({
              value: c.id, label: c.public_situation.trim() || `Untitled case ${index + 1}`,
            }))]}
            onValueChange={id => onChange({ ...step, case_id: id || null }, cases)}
          />
        </div>
        <Button type="button" variant="outline" onClick={createCase} disabled={cases.length >= 24}>
          <Plus aria-hidden="true" /> New case
        </Button>
      </div>
      {step.objectives.some(objective => objective.fact_ids.length || objective.reaction_ids.length) && (
        <p className={styles.muted}>
          Changing the case removes links to facts and reactions outside the selected case when you save the step.
          Review or add links in Assessment.
        </p>
      )}
      <AlertDialog>
        {current && <AlertDialogTrigger asChild>
          <Button id="assignment-delete-case" type="button" variant="ghost" size="sm"
            className="justify-self-start text-destructive hover:text-destructive" disabled={disabled}>
            <Trash2 aria-hidden="true" /> Delete case
          </Button>
        </AlertDialogTrigger>}
        <AlertDialogContent onCloseAutoFocus={event => {
          if (document.getElementById("assignment-delete-case")) return
          event.preventDefault()
          focusAfterEdit("assignment-case_id")
        }}>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this case?</AlertDialogTitle>
            <AlertDialogDescription>
              {sharedCount > 1
                ? `This removes the case and references to its facts and reactions from all ${sharedCount} linked steps.`
                : "This removes the case and references to its facts and reactions from this step."}
              {" Save the step to apply the deletion to the course draft."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel type="button">Keep case</AlertDialogCancel>
            <AlertDialogAction type="button" variant="destructive" onClick={() => current && onDeleteCase(current.id)}>
              Delete case
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      {sharedCount > 1 && <p className={styles.muted}>This case is shared by {sharedCount} steps. Case edits apply to all of them.</p>}
      {current && <ScenarioField id="assignment-public_situation" label={exam ? "Case summary" : "Situation"}
        value={current.public_situation} multiline
        hint={exam ? "This identifies the case and is shown if it is used for practice." : undefined}
        onChange={public_situation => onChange(step, cases.map(c => c.id === current.id ? { ...c, public_situation } : c))} />}
      {!exam && <ScenarioField id="assignment-task" label="Learner task" value={step.task} multiline
        onChange={task => onChange({ ...step, task }, cases)} />}
      <div className={styles.field}>
        <label htmlFor="assignment-estimated_minutes" className={styles.fieldLabel}>Estimated minutes</label>
        <Input id="assignment-estimated_minutes" className="w-28" type="number" min={1} max={120}
          value={step.estimated_minutes || ""} onChange={e => onChange({ ...step, estimated_minutes: Number(e.target.value) }, cases)} />
      </div>
    </div>
    <aside className={`${styles.card} ${styles.preview}`} aria-labelledby="scenario-brief-preview">
      <div className={styles.previewHeader}>
        <h3 id="scenario-brief-preview" className={styles.sectionTitle}>Learner preview</h3>
        {step.estimated_minutes > 0 && <span className={styles.previewMeta}>{step.estimated_minutes} min</span>}
      </div>
      <p className={styles.previewTitle}>{exam ? "Final patient call" : step.title.trim() || "Untitled practice step"}</p>
      {!exam && current?.public_situation.trim() && <p className="whitespace-pre-wrap wrap-anywhere">{current.public_situation}</p>}
      <p className="whitespace-pre-wrap wrap-anywhere">{exam ? defaultConversationTask : step.task}</p>
      {!exam && step.objectives.some(o => o.public_focus.trim()) && <ul className="grid list-disc gap-1 pl-5 text-sm wrap-anywhere">
        {step.objectives.filter(o => o.public_focus.trim()).map(o => <li key={o.id}>{o.public_focus}</li>)}
      </ul>}
    </aside>
  </div>
}

export function PatientRoleFields({ current, character, onChange }: {
  current: CaseSource
  character?: Character
  onChange: (value: CaseSource) => void
}) {
  const requiredName = current.required_patient_name?.trim()
  const conflict = requiredName && requiredName.toLowerCase() !== character?.name.toLowerCase()
  return <div className={styles.split}>
    <div className={styles.card}>
      <ScenarioField id="assignment-situation" label="Patient’s situation" value={current.situation}
        hint="Describe what brought the patient here and what matters to them during the call."
        multiline long onChange={situation => onChange({ ...current, situation })} />
      <ScenarioItem id="assignment-role-settings" title="Additional role settings">
        <ScenarioField id="assignment-opening" label="Opening context" value={current.opening}
          multiline onChange={opening => onChange({ ...current, opening })} />
        <ScenarioField id="assignment-missing_detail_reply" label="When the patient doesn’t know" value={current.missing_detail_reply}
          onChange={missing_detail_reply => onChange({ ...current, missing_detail_reply })} />
        <ScenarioField id="assignment-required_patient_name" label="Required patient name" value={current.required_patient_name ?? ""}
          hint="Use this only when the case depends on a specific identity." maxLength={160}
          onChange={value => onChange({ ...current, required_patient_name: value || null })} />
      </ScenarioItem>
      {conflict && <p role="alert" className="text-sm text-destructive">This case requires {requiredName}. Update the required name or change the character in the step.</p>}
    </div>
    <aside className={`${styles.card} ${styles.preview}`} aria-labelledby="scenario-assigned-character">
      <div className={styles.characterHeader}>
        <div className={styles.characterIdentity}>
          <h3 id="scenario-assigned-character" className={styles.sectionTitle}>Assigned character</h3>
          {character && <>
            <p className={styles.previewTitle}>{character.name}</p>
            <p className={`${styles.muted} capitalize`}>{character.attitude}</p>
          </>}
        </div>
        {character && <Portrait name={character.name} portraitKey={character.portrait_key} size={64} decorative />}
      </div>
      {character
        ? character.delivery.trim() && <p className="whitespace-pre-wrap wrap-anywhere text-sm">{character.delivery}</p>
        : <p className={styles.muted}>Choose a character in the step to set the voice and delivery.</p>}
    </aside>
  </div>
}
