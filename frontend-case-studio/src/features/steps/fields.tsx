"use client"

import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import styles from "@/components/ui/choice.module.css"
import { CharacterPicker, DifficultyChoices, titleCase } from "@/features/characters"
import type { Assets, Character, Step } from "@/lib/contracts"
import { cn } from "@/lib/utils"
import { asPractice } from "./model"

type Props = { step: Step; otherExam?: string; characters: Character[]; assets: Assets; onChange: (step:Step)=>void }

export function StepFields({step, otherExam, characters, assets, onChange}: Props) {
  const [confirmMode,setConfirmMode] = useState<Step["mode"] | null>(null)
  const character = characters.find(c => c.id === step.character_id)
  function changeMode(mode: Step["mode"]) {
    setConfirmMode(null)
    onChange(mode === "practice"
      ? asPractice(step)
      : {...step, mode})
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
  </>
}
