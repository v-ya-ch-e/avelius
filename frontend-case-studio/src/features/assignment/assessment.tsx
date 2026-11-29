import { Plus } from "lucide-react"
import { Button } from "@/components/ui/button"
import type { CaseSource, Objective, Step } from "@/lib/contracts"
import { focusAfterEdit, revealNewItem, ScenarioField, ScenarioItem } from "./editor-ui"
import styles from "./scenario.module.css"

function EvidenceReferences({ objective, current, onChange }: {
  objective: Objective
  current?: CaseSource
  onChange: (value: Objective) => void
}) {
  const groups = [
    { key: "fact_ids", label: "Facts", options: current?.facts.map(f => ({ id: f.id, label: f.patient_wording })) ?? [] },
    { key: "reaction_ids", label: "Reactions", options: current?.reactions.map(r => ({ id: r.id, label: r.trigger })) ?? [] },
  ] as const
  const available = groups.filter(({ key, options }) => options.length || objective[key].length)
  if (!available.length) return null
  const hasMissing = available.some(({ key, options }) => objective[key].some(id => !options.some(option => option.id === id)))
  const count = objective.fact_ids.length + objective.reaction_ids.length

  return <ScenarioItem id={`objective-${objective.id}-references`} title="Link case evidence"
    meta={hasMissing ? "Missing reference" : count ? `${count} linked` : undefined}>
    {available.map(({ key, label, options }) => {
      const missing = objective[key].filter(id => !options.some(option => option.id === id))
      return <fieldset key={key} className="grid min-w-0 gap-2">
        <legend className={styles.fieldLabel}>{label}</legend>
        {options.map(option => <label key={option.id} className="flex items-start gap-2 text-sm wrap-anywhere">
          <input type="checkbox" className="mt-1" checked={objective[key].includes(option.id)}
            onChange={e => onChange({
              ...objective,
              [key]: e.target.checked ? [...objective[key], option.id] : objective[key].filter(id => id !== option.id),
            })} />
          {option.label || "Untitled reference"}
        </label>)}
        {missing.length > 0 && <div role="alert" className="flex flex-wrap items-center gap-2 text-sm">
          A linked item is missing from this case.
          <Button type="button" size="sm" variant="outline"
            onClick={() => onChange({ ...objective, [key]: objective[key].filter(id => !missing.includes(id)) })}>
            Remove broken references
          </Button>
        </div>}
      </fieldset>
    })}
  </ScenarioItem>
}

export function AssessmentFields({ step, current, onChange }: {
  step: Step
  current?: CaseSource
  onChange: (values: Objective[]) => void
}) {
  const exam = step.mode === "exam"
  const name = exam ? "criterion" : "objective"
  function addObjective() {
    const objective: Objective = {
      id: crypto.randomUUID(), public_focus: "", demonstrated: "", partly_demonstrated: "",
      opportunity: "", fact_ids: [], reaction_ids: [],
    }
    onChange([...step.objectives, objective])
    revealNewItem(`objective-${objective.id}`)
  }

  return <section className={styles.card} aria-labelledby="scenario-criteria">
    <header className={styles.sectionBar}>
      <h3 id="scenario-criteria" className={styles.sectionTitle}>{exam ? "Exam criteria" : "Practice objectives"}</h3>
      <Button id="step-objectives" type="button" size="sm" variant="outline" onClick={addObjective} disabled={step.objectives.length >= 16}>
        <Plus aria-hidden="true" /> Add {name}
      </Button>
    </header>
    {step.objectives.length === 0 && <p className={styles.muted}>Start with one action you can verify in the transcript.</p>}
    <div className={styles.items}>
      {step.objectives.map(objective => {
        function edit(next: Objective) {
          onChange(step.objectives.map(row => row.id === next.id ? next : row))
        }
        return <ScenarioItem key={objective.id} id={`objective-${objective.id}`}
          title={objective.public_focus.trim() || `New ${name}`}
          meta={!objective.demonstrated.trim() || !objective.partly_demonstrated.trim() || !objective.opportunity.trim() ? "Needs scoring" : undefined}>
          <ScenarioField label={exam ? "Private criterion" : "Public practice focus"} value={objective.public_focus}
            maxLength={160} onChange={public_focus => edit({ ...objective, public_focus })} />
          <div className={`${styles.fieldPair} ${styles.rule}`}>
            <ScenarioField label="Full credit" value={objective.demonstrated} multiline
              onChange={demonstrated => edit({ ...objective, demonstrated })} />
            <ScenarioField label="Partial credit" value={objective.partly_demonstrated} multiline
              onChange={partly_demonstrated => edit({ ...objective, partly_demonstrated })} />
          </div>
          <ScenarioField label="When this can be assessed" value={objective.opportunity} multiline
            onChange={opportunity => edit({ ...objective, opportunity })} />
          <EvidenceReferences objective={objective} current={current} onChange={edit} />
          <Button type="button" variant="ghost" size="sm" className="justify-self-start text-destructive" onClick={() => {
            onChange(step.objectives.filter(row => row.id !== objective.id))
            focusAfterEdit("step-objectives")
          }}>Remove {name}</Button>
        </ScenarioItem>
      })}
    </div>
  </section>
}
