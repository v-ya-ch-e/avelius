"use client"

import Image from "next/image"
import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { SelectField } from "@/components/ui/select-field"
import { Textarea } from "@/components/ui/textarea"
import styles from "@/components/ui/choice.module.css"
import { CharacterPicker, DifficultyChoices, titleCase } from "@/features/characters"
import type { Assets, Character, Lesson, Step } from "@/lib/contracts"
import { cn } from "@/lib/utils"
import { asPractice, templates, type TemplateName } from "./model"
import conversation from "./assets/conversation.svg"
import clock from "./assets/clock.svg"
import followUp from "./assets/follow-up.svg"
import documentIcon from "./assets/document.svg"

const topics = [
  ["Opening a call", "Put a patient at ease", conversation],
  ["Daily routines", "Understand the patient’s routine", clock],
  ["Follow-up", "Call after discharge", followUp],
  ["Next steps", "Explain next steps", documentIcon],
] as const

type Props = { step: Step; lessons: Lesson[]; otherExam?: string; characters: Character[]; assets: Assets; disabled: boolean; onChange: (step:Step)=>void }

export function StepFields({step, lessons, otherExam, characters, assets, disabled, onChange}: Props) {
  const [suggestedTitle,setSuggestedTitle] = useState("")
  const [confirmMode,setConfirmMode] = useState<Step["mode"] | null>(null)
  const [template,setTemplate] = useState<TemplateName|null>(null)
  const [replaceId,setReplaceId] = useState("")
  const character = characters.find(c => c.id === step.character_id)
  const exam = step.mode === "exam"
  const options = topics.map(([topic,title,icon],index) => ({
    topic: exam && index===0 ? "Patient concern" : topic, title: exam && index===0 ? "Explore the patient’s concern" : title, icon,
  }))
  if (!options.some(o=>o.topic===step.topic)) options.push({topic:step.topic,title:"",icon:documentIcon})
  const suggestions: TemplateName[] = exam ? ["Acknowledge concern","Confirm next steps","Clarify and summarize"] :
    ["Open and listen","Clarify and summarize","Confirm next steps"]
  const section = exam ? "Exam grading criteria" : "Practice objectives"
  function changeMode(mode: Step["mode"]) {
    setConfirmMode(null)
    setTemplate(null)
    setReplaceId("")
    setSuggestedTitle("")
    onChange(mode === "practice"
      ? asPractice(step)
      : {...step, mode})
  }
  function applyTemplate(name:TemplateName) {
    const selected = step.objectives.find(o=>o.id===replaceId)
    const content = templates[name]
    const objectives = selected ? step.objectives.map(o=>o.id === replaceId ? {...o,...content} : o)
      : [...step.objectives,{...content,id:crypto.randomUUID(),fact_ids:[],reaction_ids:[]}]
    onChange({...step,objectives})
    setTemplate(null);setReplaceId("")
  }
  return <>
    <fieldset id="step-mode" aria-describedby="step-mode-help">
      <legend className="mb-2 font-medium">Conversation type</legend>
      <div className="flex flex-wrap gap-2">
        {(["practice", "exam"] as const).map(mode => (
          <label key={mode} className={cn(styles.option, "inline-flex min-h-[42px] min-w-24 items-center justify-center rounded-lg border px-4 py-2 text-sm font-medium")}>
            <input type="radio" className="sr-only" name="step-mode" checked={step.mode === mode}
              onChange={() => mode === "exam" && !otherExam ? changeMode(mode) : setConfirmMode(mode)} />
            {titleCase(mode)}
          </label>
        ))}
      </div>
      <p id="step-mode-help" className="mt-2 text-sm text-muted-foreground">
        {otherExam ? `“${otherExam}” is the current exam. Choose Exam to replace it.`
          : "Each published course ends with one exam."}
      </p>
      {confirmMode && <div className="mt-3 grid justify-items-start gap-2 rounded-md border p-3" data-studio-enter>
        <p className="text-sm" role="status">{confirmMode === "exam"
          ? `This conversation will become the final exam. “${otherExam}” will become practice, and its private criteria and learner task will be reset on save.`
          : "Switching to Practice clears the private grading criteria and resets the learner task when you save."}</p>
        <div className="flex flex-wrap gap-2">
          <Button type="button" size="sm" variant="outline" onClick={() => changeMode(confirmMode)}>{confirmMode === "exam" ? "Replace final exam" : "Switch to practice"}</Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => setConfirmMode(null)}>Cancel change</Button>
        </div>
      </div>}
    </fieldset>
    <div><Label htmlFor="step-title">Case title</Label>
      <Input id="step-title" className="mt-2 min-h-[42px] rounded-lg bg-secondary px-3" maxLength={160} value={step.title} onChange={e=>onChange({...step,title:e.target.value})}/>
    </div>
    <div><Label htmlFor="step-lesson">Lesson</Label>
      <SelectField id="step-lesson" className="mt-2 rounded-lg" disabled={disabled} value={step.lesson_id}
        options={lessons.map((lesson, index) => ({ value: lesson.id, label: `${index + 1}. ${lesson.title}` }))}
        onValueChange={lesson_id => onChange({...step, lesson_id})} />
    </div>
    <fieldset id="step-topic"><legend className="mb-2 font-medium">Topic</legend>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">{options.map(o=><label key={o.topic}
        className={cn(styles.option, "flex min-h-16 min-w-0 flex-col items-center justify-center gap-2 rounded-[17px] border bg-secondary p-2 text-center text-sm wrap-anywhere")}>
        <input type="radio" className="sr-only" name="step-topic" checked={step.topic===o.topic} onChange={()=>{
          const offer = o.title && step.title.trim() && step.title !== o.title
          setSuggestedTitle(offer ? o.title : "")
          onChange({...step,topic:o.topic,title:step.title.trim() ? step.title : o.title})
        }}/><Image src={o.icon} alt="" width={22} height={22} unoptimized data-studio-wordmark />{o.topic}</label>)}</div>
      {suggestedTitle && <div className="mt-2 flex flex-wrap items-center gap-2 text-sm" data-studio-enter><span>Suggested title · {suggestedTitle}</span>
        <Button type="button" variant="outline" size="sm" onClick={()=>{onChange({...step,title:suggestedTitle});setSuggestedTitle("")}}>Use suggested title</Button>
        <Button type="button" variant="ghost" size="sm" onClick={()=>setSuggestedTitle("")}>Keep my title</Button></div>}
    </fieldset>
    <div id="step-character"><CharacterPicker characters={characters} selectedId={step.character_id} onChange={c=>onChange({...step,character_id:c.id,character_revision:c.revision,difficulty_override:null})}/></div>
    <div id="step-difficulty"><DifficultyChoices options={assets.difficulties} value={step.difficulty_override ?? character?.default_difficulty ?? null}
      onChange={difficulty_override=>onChange({...step,difficulty_override})}/>
      <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
        <span>{step.difficulty_override ? `Step override · ${titleCase(step.difficulty_override)}` : character ? `Character default · ${titleCase(character.default_difficulty)}` : "Choose a character to use its default difficulty."}</span>
        {character && !step.difficulty_override && <Button type="button" variant="outline" size="sm"
          onClick={()=>onChange({...step,difficulty_override:character.default_difficulty})}>Keep {titleCase(character.default_difficulty)} for this step</Button>}
        {step.difficulty_override && <Button type="button" variant="outline" size="sm" onClick={()=>onChange({...step,difficulty_override:null})}>Use character default</Button>}
      </div>
    </div>
    <fieldset><legend className="mb-2 font-medium">{section}</legend>
      <div className="grid gap-2">
        {step.objectives.length===0 && <p className="text-sm text-muted-foreground">Choose a suggestion or add an objective in Case content and assessment.</p>}
        {step.objectives.map((o,i)=><Textarea key={o.id} aria-label={`${exam?"Private criterion":"Practice focus"} ${i+1}`}
          className="min-h-[54px] rounded-[24px] px-4" maxLength={160} value={o.public_focus} onChange={e=>onChange({...step,
            objectives:step.objectives.map(row=>row.id===o.id?{...row,public_focus:e.target.value}:row)})}/>)}
      </div>
      <div className="mt-2 grid gap-2 sm:grid-cols-3">{suggestions.map(s=><Button type="button" className="whitespace-normal aria-pressed:border-ring aria-pressed:bg-accent" variant="outline" key={s} aria-pressed={template===s} onClick={()=>{setTemplate(s);setReplaceId("")}}>{s}</Button>)}</div>
      {template && <div key={template} className="mt-3 grid gap-2 rounded-lg border bg-secondary p-3 text-sm" aria-label="Suggested objective" data-studio-enter>
        <strong>{templates[template].public_focus}</strong><p>Full evidence · {templates[template].demonstrated}</p>
        <p>Partial evidence · {templates[template].partly_demonstrated}</p><p>Opportunity · {templates[template].opportunity}</p>
        <Label htmlFor="step-apply-suggestion">Apply suggestion</Label>
        <SelectField id="step-apply-suggestion" value={replaceId} onValueChange={setReplaceId} disabled={disabled} options={[
          { value: "", label: "Add an objective" },
          ...step.objectives.map((o,i)=>({ value: o.id, label: `Replace objective ${i+1} · ${o.public_focus}` })),
        ]} />
        <div className="flex flex-wrap gap-2"><Button type="button" size="sm" disabled={!replaceId && step.objectives.length>=16} onClick={()=>applyTemplate(template)}>
          {replaceId ? "Replace selected wording" : "Add suggested objective"}</Button>
        <Button type="button" size="sm" variant="outline" onClick={()=>setTemplate(null)}>Dismiss suggestion</Button></div>
      </div>}
      {exam && <p className="mt-3 text-sm text-mint">Learners see the criteria only after completing the call.</p>}
    </fieldset>
  </>
}
