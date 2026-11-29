import { ChevronLeft, Circle, Clock3, GraduationCap, UserRound, Wifi } from "lucide-react"
import { Portrait } from "@/features/characters/portraits"
import type { CaseSource, Character, Step } from "@/lib/contracts"
import { learnerBriefForPreview } from "./preview-model"
import styles from "./preview.module.css"
import scenario from "./scenario.module.css"

export function AssignmentPreview({ step, source, character, voiceLabel }: {
  step: Step
  source?: CaseSource
  character?: Character
  voiceLabel?: string
}) {
  return <div className={styles.layout}>
    <LearnerPhone brief={learnerBriefForPreview(step, source, character)} />
    <PatientRolePreview source={source} character={character} voiceLabel={voiceLabel}
      difficulty={step.difficulty_override ?? character?.default_difficulty} />
  </div>
}

function LearnerPhone({ brief }: { brief: ReturnType<typeof learnerBriefForPreview> }) {
  return <section className={styles.phone} aria-label="iPhone learner preview">
    <div className={styles.screen}>
      <div className={styles.statusBar} aria-hidden="true">
        <span>9:41</span>
        <span className={styles.island} />
        <span className={styles.statusIcons}>
          <span className={styles.signal} /><Wifi strokeWidth={3} /><span className={styles.battery} />
        </span>
      </div>
      <div className={styles.navBar} aria-hidden="true">
        <span className={styles.back}><ChevronLeft /></span>
      </div>
      <div className={styles.scroll} tabIndex={0} role="region" aria-labelledby="iphone-preview-heading">
        <h3 id="iphone-preview-heading" className={styles.screenTitle}>Before the call</h3>
        <div className={styles.briefCard}>
          {brief.isExam && <span className={styles.exam}><GraduationCap aria-hidden="true" />Exam</span>}
          <h4 className={styles.briefTitle}>{brief.title}</h4>
          <div className={styles.patient}>
            <div className={styles.portrait}>
              {brief.portraitKey
                ? <Portrait name={brief.patient} portraitKey={brief.portraitKey} size={56} decorative />
                : <UserRound aria-hidden="true" />}
            </div>
            <div><p className={styles.patientName}>{brief.patient}</p><p className={styles.patientSubtitle}>Simulated patient</p></div>
          </div>
          {brief.brief && <p className={styles.briefText}>{brief.brief}</p>}
          {brief.estimatedMinutes !== null && <p className={styles.duration}>
            <Clock3 aria-hidden="true" />About {brief.estimatedMinutes} min
          </p>}
        </div>
        {brief.objectives.length > 0 && <div className={styles.objectives}>
          <h4 className={styles.briefTitle}>Your objectives</h4>
          <ul>{brief.objectives.map((objective, index) => <li key={index}><Circle aria-hidden="true" />{objective}</li>)}</ul>
        </div>}
      </div>
      <div className={styles.footer}>
        <span className={styles.start}>Start conversation</span>
      </div>
    </div>
  </section>
}

function PatientRolePreview({ source, character, voiceLabel, difficulty }: {
  source?: CaseSource
  character?: Character
  voiceLabel?: string
  difficulty?: Character["default_difficulty"]
}) {
  const traits = [voiceLabel, character?.attitude, difficulty].filter(Boolean)
  const role = [
    { label: "Situation", text: source?.situation },
    { label: "Delivery", text: character?.delivery },
    { label: "Opening context", text: source?.opening },
    { label: "Unknown details", text: source?.missing_detail_reply },
  ].filter(field => field.text?.trim())

  return <section className={scenario.card} aria-labelledby="private-patient-preview">
    <div className={scenario.previewHeader}>
      <h3 id="private-patient-preview" className={scenario.sectionTitle}>Patient role</h3>
      <span className={scenario.muted}>Educator only</span>
    </div>
    {character
      ? <div className="grid gap-1">
        <p className={scenario.previewTitle}>{character.name}</p>
        <p className={`${scenario.muted} capitalize`}>{traits.join(" · ")}</p>
      </div>
      : <p className={scenario.muted}>Assign a character to preview their delivery.</p>}
    {role.length > 0 && <dl className="grid gap-3 whitespace-pre-wrap wrap-anywhere text-sm">
      {role.map(({ label, text }) => <div key={label}><dt className="font-semibold">{label}</dt><dd>{text}</dd></div>)}
    </dl>}
    {source && source.facts.length > 0 && <div className={scenario.rule}>
      <h4 className="font-semibold">Facts</h4>
      <ul className="mt-2 grid gap-2 text-sm wrap-anywhere">{source.facts.map(fact => <li key={fact.id}>
        {fact.patient_wording} <span className={scenario.muted}>· {fact.knowledge.replaceAll("_", " ")} · {fact.disclosure.replaceAll("_", " ")}</span>
        <p>{[...fact.approaches, ...fact.boundaries].join(" ")}</p>
      </li>)}</ul>
    </div>}
    {source && source.reactions.length > 0 && <div className={scenario.rule}>
      <h4 className="font-semibold">Reactions</h4>
      <dl className="mt-2 grid gap-2 text-sm wrap-anywhere">{source.reactions.map(reaction => <div key={reaction.id}>
        <dt className="font-medium">{reaction.trigger}</dt><dd>{reaction.response}</dd>
      </div>)}</dl>
    </div>}
  </section>
}
