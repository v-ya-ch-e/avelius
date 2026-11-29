"use client"

import { useId, useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { SelectField } from "@/components/ui/select-field"
import { Textarea } from "@/components/ui/textarea"
import type { AssignmentReview, CaseSource, Character, Objective, Step } from "@/lib/contracts"

type Props = {
  step: Step
  cases: CaseSource[]
  characters: Character[]
  disabled: boolean
  onChange: (step: Step, cases: CaseSource[]) => void
  loadSavedAssignment?: () => Promise<AssignmentReview>
}
type Fact = CaseSource["facts"][number]
function Field({
  label,
  value,
  onChange,
  id,
  maxLength,
  multi = false,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  id?: string
  maxLength?: number
  multi?: boolean
}) {
  const generated = useId()
  return (
    <div className="grid gap-1.5">
      <label htmlFor={id ?? generated} className="text-sm font-medium">
        {label}
      </label>
      {multi ? (
        <Textarea id={id ?? generated} maxLength={maxLength} value={value} onChange={(e) => onChange(e.target.value)} />
      ) : (
        <Input id={id ?? generated} value={value} onChange={(e) => onChange(e.target.value)} />
      )}
    </div>
  )
}
const emptyObjective = (): Objective => ({
  id: crypto.randomUUID(),
  public_focus: "",
  demonstrated: "",
  partly_demonstrated: "",
  opportunity: "",
  fact_ids: [],
  reaction_ids: [],
})
function emptyCase(): CaseSource {
  return {
    id: crypto.randomUUID(),
    revision: 1,
    public_situation: "",
    opening: "",
    situation: "",
    facts: [],
    reactions: [],
    missing_detail_reply: "",
    required_patient_name: null,
  }
}
function emptyFact(): Fact {
  return {
    id: crypto.randomUUID(),
    knowledge: "known",
    patient_wording: "",
    clinician_truth: "",
    disclosure: "when_asked",
    approaches: [],
    boundaries: [],
  }
}
const group = "grid gap-3 rounded-xl border bg-secondary p-4"
export function AssignmentEditor({ step, cases, characters, disabled, onChange, loadSavedAssignment }: Props) {
  const [review, setReview] = useState<AssignmentReview | null>(null)
  const [reviewState, setReviewState] = useState("")
  const current = cases.find((c) => c.id === step.case_id)
  const exam = step.mode === "exam"
  const objectiveName = exam ? "criterion" : "objective"
  const patient = characters.find((c) => c.id === step.character_id)
  const conflict = current?.required_patient_name && current.required_patient_name !== patient?.name
  function update(changes: Partial<Step>) {
    onChange({ ...step, ...changes }, cases)
  }
  function revise(c: CaseSource) {
    onChange(
      step,
      cases.map((entry) => (entry.id === c.id ? c : entry)),
    )
  }
  function editFact(c: CaseSource, fact: Fact) {
    revise({ ...c, facts: c.facts.map((row) => (row.id === fact.id ? fact : row)) })
  }
  function editObjective(row: Objective) {
    update({ objectives: step.objectives.map((o) => (o.id === row.id ? row : o)) })
  }
  function addObjective() {
    const objective = emptyObjective()
    update({ objectives: [...step.objectives, objective] })
    requestAnimationFrame(() => {
      const row = document.getElementById(`objective-${objective.id}`)
      const details = row?.querySelector("details")
      if (details) details.open = true
      row?.querySelector("textarea")?.focus()
    })
  }
  function removeObjective(id: string) {
    update({ objectives: step.objectives.filter((row) => row.id !== id) })
    requestAnimationFrame(() => document.getElementById("step-objectives")?.focus())
  }
  async function readReview() {
    if (!loadSavedAssignment) return
    setReview(null)
    setReviewState("Loading saved assignment…")
    try {
      setReview(await loadSavedAssignment())
      setReviewState("")
    } catch (reason) {
      setReviewState(reason instanceof Error ? reason.message : "The saved assignment is unavailable.")
    }
  }
  return <>
    <section className="grid gap-3" aria-labelledby="step-assessment-heading">
      <h3 id="step-assessment-heading" className="font-medium">{exam ? "Exam grading criteria" : "Practice objectives"}</h3>
      {step.objectives.map((o, i) => (
        <fieldset key={o.id} id={`objective-${o.id}`} className={group}>
          <legend className="sr-only">{exam ? "Criterion" : "Objective"} {i + 1}</legend>
          <Field
            label={exam ? "Private criterion" : "Public practice focus"}
            value={o.public_focus}
            onChange={(v) => editObjective({ ...o, public_focus: v })}
            maxLength={160}
            multi
          />
          <details>
            <summary className="cursor-pointer text-sm font-medium">Scoring details</summary>
            <div className="mt-3 grid gap-3">
              <Field
                label="Observable action for full evidence"
                value={o.demonstrated}
                onChange={(demonstrated) => editObjective({ ...o, demonstrated })}
              />
              <Field
                label="Partial evidence"
                value={o.partly_demonstrated}
                onChange={(v) => editObjective({ ...o, partly_demonstrated: v })}
              />
              <Field
                label="Opportunity to demonstrate"
                value={o.opportunity}
                onChange={(opportunity) => editObjective({ ...o, opportunity })}
              />
              <div id={`objective-${o.id}-references`} className="grid gap-3 empty:hidden">
                {(["fact_ids", "reaction_ids"] as const).map((key) => {
                  const options =
                    key === "fact_ids"
                      ? (current?.facts ?? []).map((f) => ({ id: f.id, label: f.patient_wording }))
                      : (current?.reactions ?? []).map((r) => ({ id: r.id, label: r.trigger }))
                  const missing = o[key].filter((id) => !options.some((r) => r.id === id))
                  if (!options.length && !missing.length) return null
                  return (
                    <fieldset key={key} className="grid gap-1">
                      <legend className="text-sm">
                        {key === "fact_ids" ? "Referenced facts" : "Referenced reactions"}
                      </legend>
                      {options.map((row) => (
                        <label key={row.id} className="flex items-start gap-2 text-sm">
                          <input
                            type="checkbox"
                            checked={o[key].includes(row.id)}
                            onChange={(e) =>
                              editObjective({
                                ...o,
                                [key]: e.target.checked
                                  ? [...o[key], row.id]
                                  : o[key].filter((id) => id !== row.id),
                              })
                            }
                          />
                          {row.label || "Untitled reference"}
                        </label>
                      ))}
                      {missing.length > 0 && (
                        <div role="alert">
                          A referenced item is missing.{" "}
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              editObjective({ ...o, [key]: o[key].filter((id) => !missing.includes(id)) })
                            }
                          >
                            Remove broken references
                          </Button>
                        </div>
                      )}
                    </fieldset>
                  )
                })}
              </div>
              <Button
                type="button"
                variant="outline"
                className="justify-self-start"
                onClick={() => removeObjective(o.id)}
              >
                Remove {objectiveName}
              </Button>
            </div>
          </details>
        </fieldset>
      ))}
      <Button
        id="step-objectives"
        type="button"
        variant="outline"
        className="justify-self-start"
        disabled={step.objectives.length >= 16}
        onClick={addObjective}
      >
        Add {objectiveName}
      </Button>
    </section>
    <details id="step-assignment" className="rounded-xl border p-4">
      <summary className="cursor-pointer font-medium">Case setup</summary>
      <div className="mt-5 grid gap-6">
        <section className="grid gap-3">
          <div className="grid min-w-0 gap-1.5">
            <label htmlFor="assignment-case_id" className="text-sm font-medium">Authored case</label>
            <SelectField
              id="assignment-case_id"
              disabled={disabled}
              value={step.case_id ?? ""}
              onValueChange={(caseId) => update({ case_id: caseId || null })}
              options={[{ value: "", label: "Unassigned" }, ...cases.map((c) => ({
                value: c.id, label: c.public_situation || "New case",
              }))]}
            />
          </div>
          <Button
            type="button"
            variant="outline"
            className="justify-self-start"
            disabled={cases.length >= 24}
            onClick={() => {
              const c = emptyCase()
              onChange({ ...step, case_id: c.id }, [...cases, c])
            }}
          >
            Create case
          </Button>
          {current && (
            <Field
              id="assignment-public_situation"
              label="Public situation"
              value={current.public_situation}
              onChange={(v) => revise({ ...current, public_situation: v })}
              multi
            />
          )}
          {!exam && (
            <Field
              id="assignment-task"
              label="Learner task"
              value={step.task}
              onChange={(task) => update({ task })}
              multi
            />
          )}
          <label htmlFor="assignment-estimated_minutes">
            Estimated minutes
            <Input
              id="assignment-estimated_minutes"
              type="number"
              min={1}
              max={120}
              value={step.estimated_minutes || ""}
              onChange={(e) => update({ estimated_minutes: Number(e.target.value) })}
            />
          </label>
        </section>
        {current && (
          <section className="grid gap-4">
            <h3 className="text-lg font-medium">Private patient knowledge</h3>
            <Field
              id="assignment-situation"
              label="Patient’s situation"
              value={current.situation}
              onChange={(situation) => revise({ ...current, situation })}
              multi
            />
            <Field
              id="assignment-opening"
              label="Opening words"
              value={current.opening}
              onChange={(opening) => revise({ ...current, opening })}
            />
            <Field
              id="assignment-missing_detail_reply"
              label="Response to an unknown detail"
              value={current.missing_detail_reply}
              onChange={(v) => revise({ ...current, missing_detail_reply: v })}
            />
            <Field
              id="assignment-required_patient_name"
              label="Required patient identity (optional)"
              value={current.required_patient_name ?? ""}
              onChange={(v) => revise({ ...current, required_patient_name: v || null })}
            />
            {conflict && (
              <p role="alert" className="text-destructive">
                This case requires {current.required_patient_name}. Change the required identity or assign
                that character.
              </p>
            )}
            {current.facts.map((f, i) => (
              <fieldset key={f.id} className={group}>
                <legend>Fact {i + 1}</legend>
                <Field
                  label="Clinician-only truth"
                  value={f.clinician_truth}
                  onChange={(v) => editFact(current, { ...f, clinician_truth: v })}
                />
                <Field
                  label="Patient’s own words"
                  value={f.patient_wording}
                  onChange={(v) => editFact(current, { ...f, patient_wording: v })}
                />
                <div className="grid min-w-0 gap-1.5">
                  <label htmlFor={`fact-${f.id}-knowledge`} className="text-sm font-medium">Patient knowledge</label>
                  <SelectField<Fact["knowledge"]>
                    id={`fact-${f.id}-knowledge`}
                    disabled={disabled}
                    value={f.knowledge}
                    onValueChange={(knowledge) => editFact(current, { ...f, knowledge })}
                    options={[
                      { value: "known", label: "Known" },
                      { value: "uncertain", label: "Uncertain" },
                      { value: "not_known", label: "Unknown to patient" },
                    ]}
                  />
                </div>
                <div className="grid min-w-0 gap-1.5">
                  <label htmlFor={`fact-${f.id}-disclosure`} className="text-sm font-medium">Disclosure</label>
                  <SelectField<Fact["disclosure"]>
                    id={`fact-${f.id}-disclosure`}
                    disabled={disabled}
                    value={f.disclosure}
                    onValueChange={(disclosure) => editFact(current, { ...f, disclosure })}
                    options={[
                      { value: "opening", label: "At opening" },
                      { value: "when_asked", label: "When asked" },
                      { value: "sensitive", label: "Sensitive" },
                    ]}
                  />
                </div>
                <Field
                  label="Allowed approaches (one per line)"
                  value={f.approaches.join("\n")}
                  onChange={(v) => editFact(current, { ...f, approaches: v ? v.split("\n") : [] })}
                  multi
                />
                <Field
                  label="Disclosure boundaries (one per line)"
                  value={f.boundaries.join("\n")}
                  onChange={(v) => editFact(current, { ...f, boundaries: v ? v.split("\n") : [] })}
                  multi
                />
                <Button
                  type="button"
                  variant="outline"
                  onClick={() =>
                    revise({ ...current, facts: current.facts.filter((row) => row.id !== f.id) })
                  }
                >
                  Remove fact {i + 1}
                </Button>
              </fieldset>
            ))}
            <Button
              type="button"
              variant="outline"
              disabled={current.facts.length >= 48}
              onClick={() => revise({ ...current, facts: [...current.facts, emptyFact()] })}
            >
              Add fact
            </Button>
            {current.reactions.map((r, i) => (
              <fieldset className={group} key={r.id}>
                <legend>Reaction {i + 1}</legend>
                <Field
                  label="When this happens"
                  value={r.trigger}
                  onChange={(trigger) =>
                    revise({
                      ...current,
                      reactions: current.reactions.map((x) => (x.id === r.id ? { ...r, trigger } : x)),
                    })
                  }
                />
                <Field
                  label="Patient response"
                  value={r.response}
                  onChange={(response) =>
                    revise({
                      ...current,
                      reactions: current.reactions.map((x) => (x.id === r.id ? { ...r, response } : x)),
                    })
                  }
                />
                <Button
                  type="button"
                  variant="outline"
                  onClick={() =>
                    revise({ ...current, reactions: current.reactions.filter((x) => x.id !== r.id) })
                  }
                >
                  Remove reaction {i + 1}
                </Button>
              </fieldset>
            ))}
            <Button
              type="button"
              variant="outline"
              disabled={current.reactions.length >= 24}
              onClick={() =>
                revise({
                  ...current,
                  reactions: [...current.reactions, { id: crypto.randomUUID(), trigger: "", response: "" }],
                })
              }
            >
              Add reaction
            </Button>
          </section>
        )}
        {loadSavedAssignment && (
          <section className={group}>
            <h3>Saved patient assignment</h3>
            <Button type="button" variant="outline" onClick={readReview}>
              Inspect saved role card
            </Button>
            {reviewState && <p role="status">{reviewState}</p>}
            {review && (
              <div className="grid gap-2">
                <p>
                  Saved revision {review.draft_revision} · {review.actor.name} · {review.actor.difficulty}
                </p>
                <p>
                  Voice · {review.actor.voice}. Attitude · {review.actor.attitude}.
                </p>
                <p>
                  {review.brief.title} · {review.brief.estimated_minutes} min
                </p>
                <p>{review.brief.task}</p>
                <p>{review.actor.situation}</p>
                <p>{review.actor.delivery}</p>
                <p>{review.actor.opening}</p>
                {review.actor.facts.map((f) => (
                  <p key={f.id}>
                    {f.patient_wording} · {f.knowledge.replaceAll("_", " ")} ·{" "}
                    {f.disclosure.replaceAll("_", " ")}. {[...f.approaches, ...f.boundaries].join(" ")}
                  </p>
                ))}
                {review.actor.reactions.map((r) => (
                  <p key={r.id}>
                    {r.trigger} — {r.response}
                  </p>
                ))}
                <p>{review.actor.missing_detail_reply}</p>
              </div>
            )}
          </section>
        )}
      </div>
    </details>
  </>
}
