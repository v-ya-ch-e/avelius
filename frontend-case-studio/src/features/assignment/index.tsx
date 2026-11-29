"use client"

import { useRef } from "react"
import { ArrowUpRight, ClipboardCheck, FileText, ListTree, ScanEye, UserRound, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog"
import { SelectField } from "@/components/ui/select-field"
import type { AssignmentReview, CaseSource, Character, Step } from "@/lib/contracts"
import { AssessmentFields } from "./assessment"
import { LearnerBriefFields, PatientRoleFields } from "./case-fields"
import { FactsAndReactions } from "./facts"
import { scenarioSections, type ScenarioSection } from "./model"
import { SavedAssignmentPreview } from "./preview"
import styles from "./scenario.module.css"

const sections = {
  brief: { label: "Learner brief", icon: FileText },
  patient: { label: "Patient role", icon: UserRound },
  facts: { label: "Facts & reactions", icon: ListTree },
  assessment: { label: "Assessment", icon: ClipboardCheck },
  preview: { label: "Saved preview", icon: ScanEye },
}

export function AssignmentEditor({
  step, cases, character, sharedCount, disabled, section, onSectionChange, onChange, onDeleteCase, loadSavedAssignment,
}: {
  step: Step
  cases: CaseSource[]
  character?: Character
  sharedCount: number
  disabled: boolean
  section: ScenarioSection | null
  onSectionChange: (section: ScenarioSection | null) => void
  onChange: (step: Step, cases: CaseSource[]) => void
  onDeleteCase: (id: string) => void
  loadSavedAssignment?: () => Promise<AssignmentReview>
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const current = cases.find(c => c.id === step.case_id)
  const exam = step.mode === "exam"
  const count = step.objectives.length
  const criteria = exam ? (count === 1 ? "criterion" : "criteria") : (count === 1 ? "objective" : "objectives")
  const active = section ?? "brief"
  const availableSections = scenarioSections.filter(key => key !== "preview" || loadSavedAssignment)
  const description = {
    brief: exam ? "Set the case and duration. Learners start with a neutral brief." : "Set what the learner sees before the call.",
    patient: "Give the patient a situation and a point of view for the call.",
    facts: "Set what the patient knows, when they share it and how they react.",
    assessment: exam ? "Learners see these criteria in the completed exam review." : "Choose observable actions to assess from the conversation.",
    preview: "Inspect the learner brief and private patient role assembled from the saved draft.",
  }

  function select(next: ScenarioSection) {
    onSectionChange(next)
    scroll.current?.scrollTo(0, 0)
  }

  function editCase(value: CaseSource) {
    onChange(step, cases.map(row => row.id === value.id ? value : row))
  }

  return <Dialog open={section !== null} onOpenChange={open => onSectionChange(open ? "brief" : null)}>
    <DialogTrigger asChild>
      <button id="step-assignment" type="button" className={styles.launcher} disabled={disabled}>
        <span className={styles.iconTile}><ListTree aria-hidden="true" size={21} /></span>
        <span className={styles.launcherCopy}>
          <strong>Edit scenario</strong>
          <small>{current ? `${count} ${criteria} · ${step.estimated_minutes || "–"} min` : "Case, patient role and assessment"}</small>
        </span>
        <ArrowUpRight aria-hidden="true" size={20} className="text-muted-foreground" />
      </button>
    </DialogTrigger>
    <DialogContent
      showCloseButton={false}
      data-layout="scenario"
      className={styles.dialog}
      onOpenAutoFocus={event => {
        event.preventDefault()
        heading.current?.focus({ preventScroll: true })
      }}>
      <header className={styles.header}>
        <div className={styles.headerCopy}>
          <span className={styles.iconTile}><ListTree aria-hidden="true" size={21} /></span>
          <div className={styles.context}>
            <DialogTitle ref={heading} tabIndex={-1} className="focus-visible:outline-none">Scenario editor</DialogTitle>
            <p className={styles.contextTitle}>{step.title.trim() || (exam ? "Untitled exam" : "Untitled practice step")}</p>
          </div>
        </div>
        <DialogClose asChild>
          <Button type="button" variant="ghost" size="icon-lg" aria-label="Close scenario editor"><X aria-hidden="true" /></Button>
        </DialogClose>
      </header>
      <div className={styles.layout}>
        <nav aria-label="Scenario sections" className={styles.nav}>
          {availableSections.map(key => {
            const { label, icon: Icon } = sections[key]
            return <button key={key} type="button" aria-current={active === key ? "page" : undefined}
              aria-controls="scenario-panel" onClick={() => select(key)}>
              <Icon size={17} aria-hidden="true" className="shrink-0" />{label}
            </button>
          })}
        </nav>
        <div className={styles.sectionPicker}>
          <label htmlFor="scenario-section" className="sr-only">Scenario section</label>
          <SelectField id="scenario-section" value={active} onValueChange={select}
            options={availableSections.map(value => ({ value, label: sections[value].label }))} />
        </div>
        <div className={styles.scroll} ref={scroll}>
          <section id="scenario-panel" className={styles.panel} aria-labelledby="scenario-panel-title">
            <div>
              <h2 id="scenario-panel-title" className={styles.panelTitle}>{sections[active].label}</h2>
              <p className={styles.panelIntro}>{description[active]}</p>
            </div>
            <fieldset className="grid min-w-0 gap-4" disabled={disabled}>
              {active === "brief" && <LearnerBriefFields step={step} current={current} cases={cases}
                sharedCount={sharedCount} disabled={disabled} onChange={onChange} onDeleteCase={onDeleteCase} />}
              {active === "patient" && current && <PatientRoleFields current={current} character={character} onChange={editCase} />}
              {active === "facts" && current && <FactsAndReactions current={current} disabled={disabled} onChange={editCase} />}
              {(active === "patient" || active === "facts") && !current && <div className={styles.card}>
                <p>Choose or create a case to set the patient’s role.</p>
                <Button type="button" variant="outline" className="justify-self-start" onClick={() => select("brief")}>Go to learner brief</Button>
              </div>}
              {active === "assessment" && <AssessmentFields step={step} current={current}
                onChange={objectives => onChange({ ...step, objectives }, cases)} />}
              {active === "preview" && loadSavedAssignment && <SavedAssignmentPreview load={loadSavedAssignment} />}
            </fieldset>
          </section>
        </div>
      </div>
      <footer className={styles.footer}>
        <DialogDescription>Save the step to update the course draft.</DialogDescription>
        <DialogClose asChild><Button type="button">Done</Button></DialogClose>
      </footer>
    </DialogContent>
  </Dialog>
}
