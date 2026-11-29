import { Plus } from "lucide-react"
import { Button } from "@/components/ui/button"
import { SelectField } from "@/components/ui/select-field"
import type { CaseSource } from "@/lib/contracts"
import { focusAfterEdit, revealNewItem, ScenarioField, ScenarioItem } from "./editor-ui"
import styles from "./scenario.module.css"

type Fact = CaseSource["facts"][number]
type Reaction = CaseSource["reactions"][number]
const knowledgeOptions = [
  { value: "known", label: "Known" },
  { value: "uncertain", label: "Uncertain" },
  { value: "not_known", label: "Unknown to patient" },
] satisfies { value: Fact["knowledge"]; label: string }[]
const disclosureOptions = [
  { value: "opening", label: "At opening" },
  { value: "when_asked", label: "When asked" },
  { value: "sensitive", label: "Sensitive" },
] satisfies { value: Fact["disclosure"]; label: string }[]

function FactFields({ fact, disabled, onChange }: { fact: Fact; disabled: boolean; onChange: (fact: Fact) => void }) {
  return <>
    <div className={styles.fieldPair}>
      <div className={styles.field}>
        <label htmlFor={`fact-${fact.id}-knowledge`} className={styles.fieldLabel}>Patient knowledge</label>
        <SelectField<Fact["knowledge"]> id={`fact-${fact.id}-knowledge`} disabled={disabled}
          options={knowledgeOptions} value={fact.knowledge} onValueChange={knowledge => onChange({ ...fact, knowledge })} />
      </div>
      <div className={styles.field}>
        <label htmlFor={`fact-${fact.id}-disclosure`} className={styles.fieldLabel}>Disclosure</label>
        <SelectField<Fact["disclosure"]> id={`fact-${fact.id}-disclosure`} disabled={disabled}
          options={disclosureOptions} value={fact.disclosure} onValueChange={disclosure => onChange({ ...fact, disclosure })} />
      </div>
      <ScenarioField label="Patient’s own words" value={fact.patient_wording} multiline
        onChange={patient_wording => onChange({ ...fact, patient_wording })} />
      <ScenarioField label="Clinician-only truth" value={fact.clinician_truth} multiline
        onChange={clinician_truth => onChange({ ...fact, clinician_truth })} />
    </div>
    <div className={`${styles.fieldPair} ${styles.rule}`}>
      <ScenarioField label="Questions that allow disclosure" value={fact.approaches.join("\n")} multiline hint="One approach per line."
        onChange={value => onChange({ ...fact, approaches: value ? value.split("\n") : [] })} />
      <ScenarioField label="Disclosure boundaries" value={fact.boundaries.join("\n")} multiline hint="One boundary per line."
        onChange={value => onChange({ ...fact, boundaries: value ? value.split("\n") : [] })} />
    </div>
  </>
}

export function FactsAndReactions({ current, disabled, onChange }: {
  current: CaseSource
  disabled: boolean
  onChange: (value: CaseSource) => void
}) {
  function addFact() {
    const fact: Fact = {
      id: crypto.randomUUID(), knowledge: "known", patient_wording: "", clinician_truth: "",
      disclosure: "when_asked", approaches: [], boundaries: [],
    }
    onChange({ ...current, facts: [...current.facts, fact] })
    revealNewItem(`assignment-fact-${fact.id}`)
  }
  function addReaction() {
    const reaction: Reaction = { id: crypto.randomUUID(), trigger: "", response: "" }
    onChange({ ...current, reactions: [...current.reactions, reaction] })
    revealNewItem(`assignment-reaction-${reaction.id}`)
  }
  return <div className={styles.split}>
    <section className={styles.card} aria-labelledby="scenario-facts">
      <header className={styles.sectionBar}>
        <h3 id="scenario-facts" className={styles.sectionTitle}>Facts</h3>
        <Button id="assignment-facts" type="button" variant="outline" size="sm" onClick={addFact} disabled={current.facts.length >= 48}>
          <Plus aria-hidden="true" /> Add fact
        </Button>
      </header>
      {current.facts.length === 0 && <p className={styles.muted}>Add the details that matter to this conversation.</p>}
      <div className={styles.items}>
        {current.facts.map(fact => <ScenarioItem key={fact.id} id={`assignment-fact-${fact.id}`}
          title={fact.patient_wording.trim() || fact.clinician_truth.trim() || "New fact"}
          meta={disclosureOptions.find(option => option.value === fact.disclosure)?.label}>
          <FactFields fact={fact} disabled={disabled}
            onChange={next => onChange({ ...current, facts: current.facts.map(row => row.id === next.id ? next : row) })} />
          <Button type="button" variant="ghost" size="sm" className="justify-self-start text-destructive" onClick={() => {
            onChange({ ...current, facts: current.facts.filter(row => row.id !== fact.id) })
            focusAfterEdit("assignment-facts")
          }}>Remove fact</Button>
        </ScenarioItem>)}
      </div>
    </section>
    <section className={styles.card} aria-labelledby="scenario-reactions">
      <header className={styles.sectionBar}>
        <h3 id="scenario-reactions" className={styles.sectionTitle}>Reactions</h3>
        <Button id="assignment-reactions" type="button" variant="outline" size="sm" onClick={addReaction} disabled={current.reactions.length >= 24}>
          <Plus aria-hidden="true" /> Add reaction
        </Button>
      </header>
      {current.reactions.length === 0 && <p className={styles.muted}>Add a reaction when a learner’s action changes how the patient responds.</p>}
      <div className={styles.items}>
        {current.reactions.map(reaction => {
          function edit(next: Reaction) {
            onChange({ ...current, reactions: current.reactions.map(row => row.id === next.id ? next : row) })
          }
          return <ScenarioItem key={reaction.id} id={`assignment-reaction-${reaction.id}`} title={reaction.trigger.trim() || "New reaction"}>
            <div className="grid gap-3">
              <ScenarioField label="When this happens" value={reaction.trigger} multiline onChange={trigger => edit({ ...reaction, trigger })} />
              <ScenarioField label="Patient response" value={reaction.response} multiline onChange={response => edit({ ...reaction, response })} />
            </div>
            <Button type="button" variant="ghost" size="sm" className="justify-self-start text-destructive" onClick={() => {
              onChange({ ...current, reactions: current.reactions.filter(row => row.id !== reaction.id) })
              focusAfterEdit("assignment-reactions")
            }}>Remove reaction</Button>
          </ScenarioItem>
        })}
      </div>
    </section>
  </div>
}
