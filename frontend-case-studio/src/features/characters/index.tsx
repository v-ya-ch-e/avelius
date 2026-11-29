"use client"

import Image from "next/image"
import { Check, Info, LoaderCircle, Square, Volume2 } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { FloatingEditorCard } from "@/components/floating-editor-card"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { EditorSheet } from "@/components/editor-sheet"
import { cn } from "@/lib/utils"
import { characterSchema, type Assets, type Character, type Difficulty } from "@/lib/contracts"
import styles from "@/components/ui/choice.module.css"
import { playVoiceSample } from "./voice-samples"
import { Portrait, PortraitChoices } from "./portraits"

export const titleCase = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
function Glyph({ name, size = 18 }: { name: string; size?: number }) {
  const difficulty = ["introductory", "intermediate", "challenging"].includes(name)
  return <Image unoptimized alt="" width={size} height={size} src={`/design/${name}.svg`} data-studio-wordmark={!difficulty || undefined} />
}
export function CharacterPicker({
  characters,
  selectedId,
  onChange,
}: {
  characters: Character[]
  selectedId: string | null
  onChange: (c: Character) => void
}) {
  return (
    <fieldset>
      <legend className="mb-3 font-medium">Assigned character</legend>
      <div className="flex flex-wrap gap-2">
        {characters.map((c) => (
          <label
            key={c.id}
            className={cn(styles.option, styles.portrait, "flex w-[98px] flex-col items-center gap-2 rounded-xl border px-1 py-2 text-center text-sm wrap-anywhere")}
          >
            <input
              type="radio"
              aria-label={c.name}
              name="assigned-character"
              value={c.id}
              checked={selectedId === c.id}
              className="sr-only"
              onChange={() => onChange(c)}
            />
            <Portrait name={c.name} portraitKey={c.portrait_key} size={68} />
            <span>{c.name}</span>
            {selectedId === c.id && (
              <Check aria-hidden="true" className="absolute end-1.5 top-1.5 size-4 rounded-full bg-card p-0.5 text-(--link)" />
            )}
          </label>
        ))}
      </div>
      {!characters.length && <p>No characters are available to assign.</p>}
    </fieldset>
  )
}
export function DifficultyChoices({
  value,
  onChange,
  legend = "Difficulty",
  options = ["introductory", "intermediate", "challenging"],
}: {
  value: Difficulty | null
  onChange: (v: Difficulty) => void
  legend?: string
  options?: Difficulty[]
}) {
  return (
    <fieldset>
      <legend className="mb-2 font-medium">{legend}</legend>
      <div className="grid gap-2 sm:grid-cols-3">
        {options.map((d) => (
          <label
            key={d}
            className={cn(styles.option, "flex min-h-[72px] items-center gap-3 rounded-[22px] border p-3 text-sm")}
          >
            <input
              type="radio"
              className="sr-only"
              name={legend}
              checked={value === d}
              onChange={() => onChange(d)}
            />
            <span
              className={cn(
                "grid size-11 shrink-0 place-items-center rounded-xl",
                d === "introductory"
                  ? "bg-[#263d35]"
                  : d === "challenging"
                    ? "bg-[#44382e]"
                    : "bg-[#273646]",
              )}
            >
              <Glyph name={d} size={20} />
            </span>
            {titleCase(d)}
          </label>
        ))}
      </div>
    </fieldset>
  )
}
function CharacterCard({ character, voices, onEdit }: {
  character: Character
  voices: Assets["voices"]
  onEdit?: (character: Character, trigger: HTMLButtonElement) => void
}) {
  return (
    <Card
      id={onEdit ? `character-card-${character.id}` : undefined}
      className={cn(
        "relative min-w-0 gap-3 rounded-[20px] p-4 shadow-none",
        onEdit && "transition-[background-color,border-color,opacity] duration-200 ease-(--studio-ease) focus-within:border-ring hover:border-ring/60 hover:bg-secondary active:bg-accent/60 data-[editor-card-lifted]:opacity-20",
      )}
    >
      <div className="flex items-start gap-3.5">
        <div aria-hidden="true" className="grid shrink-0 rounded-full ring-1 ring-border [&>span]:text-2xl">
          <Portrait name={character.name} portraitKey={character.portrait_key} size={72} />
        </div>
        <div className="min-w-0 flex-1">
          <h2 className="text-xl leading-tight font-semibold wrap-anywhere">{character.name}</h2>
          <p className="mt-1 line-clamp-2 text-sm leading-snug wrap-anywhere text-muted-foreground">{character.delivery}</p>
        </div>
      </div>
      <div className="mt-auto flex flex-wrap gap-1.5 border-t pt-3">
        {[
          [voices.find(voice => voice.key === character.voice_key)?.label ?? "Voice unavailable", "mic"],
          [titleCase(character.attitude), "attitude"],
          [titleCase(character.default_difficulty), "difficulty"],
        ].map(([label, glyph]) => (
          <Badge key={glyph} variant="secondary" className="min-h-7 max-w-full gap-1 bg-accent px-2 whitespace-normal">
            <Glyph name={glyph} size={14} />
            <span className="min-w-0 wrap-anywhere">{label}</span>
          </Badge>
        ))}
      </div>
      {onEdit && <button
        id={`edit-character-${character.id}`}
        type="button"
        className="absolute -inset-px cursor-pointer rounded-[inherit]"
        onClick={event => onEdit(character, event.currentTarget)}
        aria-label={`Edit ${character.name}`}
        aria-haspopup="dialog"
      />}
    </Card>
  )
}

export function CharacterGrid({
  characters,
  assets,
  onEdit,
  focusId,
}: {
  characters: Character[]
  assets: Assets
  onEdit: (c: Character, trigger: HTMLButtonElement) => void
  focusId?: string
}) {
  useEffect(() => {
    if (focusId) document.getElementById("edit-character-" + focusId)?.focus()
  }, [focusId])
  return (
    <section aria-labelledby="characters-title">
      <h1 id="characters-title" className="mb-6 text-[32px] font-medium">
        Characters
      </h1>
      {!characters.length && <p>No characters are assigned to this workspace.</p>}
      <div className="grid gap-x-3 gap-y-5 md:grid-cols-2 xl:grid-cols-3">
        {characters.map(character => <CharacterCard key={character.id} character={character} voices={assets.voices} onEdit={onEdit} />)}
      </div>
    </section>
  )
}
type SettingsProps = {
  initial: Character
  isNew: boolean
  assets: Assets
  onCancel: () => void
  returnFocus?: HTMLElement | null
  onSave: (c: Character, isNew: boolean) => Promise<void>
  readCurrent: (id: string) => Promise<Character>
  restored?: Character
  onPending?: (base: Character, value: Character | null) => void
}
export function CharacterSettings({
  initial,
  isNew,
  assets,
  onSave,
  readCurrent,
  onCancel,
  returnFocus,
  restored,
  onPending,
}: SettingsProps) {
  const [base, setBase] = useState(initial)
  const [value, setValue] = useState(restored ?? initial)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [issues, setIssues] = useState<{ path: string; message: string }[]>([])
  const [current, setCurrent] = useState<Character | null>(null)
  const voiceAvailable = assets.voices.some((voice) => voice.key === value.voice_key)
  const dirty = JSON.stringify(base) !== JSON.stringify(value)
  useEffect(() => {
    onPending?.(base, dirty ? value : null)
  }, [base, dirty, value, onPending])
  function change<K extends keyof Character>(key: K, v: Character[K]) {
    setValue((old) => ({ ...old, [key]: v }))
  }
  async function submit() {
    if (current) return
    setIssues([])
    if (!voiceAvailable) {
      setError("Select an available voice.")
      return
    }
    if (!characterSchema.safeParse(value).success) {
      setError("Check the name, patient delivery and catalogue selections.")
      return
    }
    setBusy(true)
    setError("")
    try {
      await onSave(value, isNew)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The character could not be saved. Try again.")
      if (reason && typeof reason === "object" && "fields" in reason && Array.isArray(reason.fields))
        setIssues(reason.fields)
      if (!isNew && reason && typeof reason === "object" && "status" in reason && reason.status === 409) {
        try {
          setCurrent(await readCurrent(value.id))
        } catch {
          setError("The current character revision could not be read. Try saving again.")
        }
      }
    } finally {
      setBusy(false)
    }
  }
  function reapply(head: Character) {
    const next = { ...head }
    for (const key of [
      "name",
      "voice_key",
      "attitude",
      "default_difficulty",
      "delivery",
      "portrait_key",
    ] as const) {
      if (value[key] !== base[key]) Object.assign(next, { [key]: value[key] })
    }
    setBase(head)
    setValue(next)
    setCurrent(null)
    setError("")
  }
  return (
    <EditorSheet
      title="Character settings"
      saveLabel="Save character"
      dirty={dirty}
      busy={busy}
      onSave={submit}
      onCancel={onCancel}
      returnFocus={returnFocus}
      context={!isNew && <FloatingEditorCard sourceId={`character-card-${initial.id}`} className="max-w-md">
        <section aria-label="Character preview">
          <CharacterCard character={value} voices={assets.voices} />
        </section>
      </FloatingEditorCard>}
    >
      <fieldset disabled={busy} className="grid min-w-0 gap-7">
        {error && (
          <p role="alert" className="text-destructive">
            {error}
          </p>
        )}
        {issues.length > 0 && (
          <ul>
            {issues.map(({ path, message }, i) => (
              <li key={i}>
                <button
                  type="button"
                  className="underline"
                  onClick={() => {
                    const field = path.split("/").at(-1)
                    const fieldId = (
                      {
                        name: "character-name",
                        delivery: "delivery",
                        portrait_key: "portrait",
                        voice_key: "character-voice",
                        attitude: "character-attitude",
                        default_difficulty: "character-difficulty",
                      } as Record<string, string>
                    )[field ?? ""]
                    const node = fieldId && document.getElementById(fieldId)
                    if (node) {
                      const panel = node.closest("details")
                      if (panel) panel.open = true
                      ;(node.querySelector<HTMLElement>("input") ?? node).focus()
                    }
                  }}
                >
                  {message}
                </button>
              </li>
            ))}
          </ul>
        )}
        {current && (
          <div className="rounded-lg border p-3">
            <p>
              Opened revision {base.revision}. Saved revision {current.revision}.
            </p>
            <ul>
              {(
                ["name", "voice_key", "attitude", "delivery", "default_difficulty", "portrait_key"] as const
              )
                .filter((k) => current[k] !== base[k])
                .map((k) => (
                  <li key={k}>
                    {titleCase(k.replaceAll("_", " "))} · saved {current[k]} · yours {value[k]}
                  </li>
                ))}
            </ul>
            <Button type="button" onClick={() => reapply(current)}>
              Reapply my edits
            </Button>{" "}
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setBase(current)
                setValue(current)
                setCurrent(null)
                setError("")
              }}
            >
              Use saved character
            </Button>
          </div>
        )}
        <div>
          <Label htmlFor="character-name">Character name</Label>
          <Input
            id="character-name"
            className="mt-2"
            required
            maxLength={160}
            value={value.name}
            onChange={(e) => change("name", e.target.value)}
          />
        </div>
        <VoiceChoices voices={assets.voices} selected={value.voice_key} available={voiceAvailable}
          onChange={(key) => change("voice_key", key)} />
        <fieldset id="character-attitude">
          <legend className="mb-2 font-medium">Attitude</legend>
          <div className="flex flex-wrap gap-2">
            {assets.attitudes.map((a) => (
              <Choice
                key={a}
                name="attitude"
                label={titleCase(a)}
                checked={value.attitude === a}
                onChange={() => change("attitude", a)}
              />
            ))}
          </div>
        </fieldset>
        <div id="character-difficulty">
          <DifficultyChoices
            value={value.default_difficulty}
            options={assets.difficulties}
            legend="Default difficulty"
            onChange={(v) => change("default_difficulty", v)}
          />
        </div>
        <div className="flex items-start gap-3 rounded-lg border p-4">
          <Info aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-muted-foreground" />
          <div>
            Difficulty starts with the character
            <p className="mt-2 text-sm text-muted-foreground">
              Each practice step or exam can override this default.
            </p>
          </div>
        </div>
        <details open={isNew || undefined}>
          <summary className="cursor-pointer">Portrait and patient delivery</summary>
          <div className="mt-3 grid gap-3">
            <Label htmlFor="portrait">Portrait</Label>
            <PortraitChoices name={value.name} value={value.portrait_key} disabled={busy} catalogue={assets.portraits}
              onChange={(key) => change("portrait_key", key)} />
            <Label htmlFor="delivery">Patient delivery</Label>
            <Textarea
              id="delivery"
              required
              maxLength={2000}
              value={value.delivery}
              onChange={(e) => change("delivery", e.target.value)}
            />
          </div>
        </details>
      </fieldset>
    </EditorSheet>
  )
}

function VoiceChoices({ voices, selected, available, onChange }: {
  voices: Assets["voices"]
  selected: Character["voice_key"]
  available: boolean
  onChange: (voice: Character["voice_key"]) => void
}) {
  const stopSample = useRef<(() => void) | null>(null)
  const [preview, setPreview] = useState<{ voice: Character["voice_key"]; loading: boolean } | null>(null)
  const [message, setMessage] = useState("")

  useEffect(() => () => {
    stopSample.current?.()
  }, [])

  function togglePreview(voice: Assets["voices"][number]) {
    stopSample.current?.()
    stopSample.current = null
    setMessage("")
    if (preview?.voice === voice.key) {
      setPreview(null)
      return
    }

    setPreview({ voice: voice.key, loading: true })
    stopSample.current = playVoiceSample(voice.key, (status) => {
      if (status === "playing") {
        setPreview({ voice: voice.key, loading: false })
        return
      }
      stopSample.current = null
      setPreview(null)
      if (status === "error") setMessage(`Could not play the sample for ${voice.label}. Try again.`)
    })
  }

  return (
    <fieldset id="character-voice">
      <legend className="mb-2 font-medium">Voice</legend>
      {!available && <p className="mb-2 text-sm text-muted-foreground">
        {voices.length ? "The selected voice is unavailable. Choose another voice." : "No voices are available."}
      </p>}
      <div className="flex flex-wrap gap-2">
        {voices.map((voice) => {
          const active = preview?.voice === voice.key
          const label = `${active ? "Stop" : "Play"} voice sample for ${voice.label}`
          const Icon = active ? (preview.loading ? LoaderCircle : Square) : Volume2
          return (
            <div key={voice.key} className={cn(styles.option, "flex min-h-[42px] min-w-0 flex-[1_1_10rem] rounded-lg border")}>
              <label className="flex min-w-0 flex-1 cursor-pointer items-center justify-center py-2 ps-3 text-center text-sm wrap-anywhere has-disabled:cursor-default">
                <input className="sr-only" type="radio" name="voice" checked={selected === voice.key}
                  onChange={() => onChange(voice.key)} />
                {voice.label}
              </label>
              <button type="button" aria-label={label} title={label}
                className={cn(
                  "group/preview grid w-[42px] shrink-0 place-items-center rounded-lg outline-none transition-colors duration-200 ease-(--studio-ease) hover:text-foreground focus-visible:text-foreground disabled:pointer-events-none",
                  active ? "text-(--link)" : "text-muted-foreground",
                )}
                onClick={() => togglePreview(voice)}>
                <span className="grid size-8 place-items-center rounded-full border border-current/70 duration-200 ease-(--studio-ease) group-focus-visible/preview:outline-2 group-focus-visible/preview:outline-offset-2 group-focus-visible/preview:outline-ring motion-safe:transition-transform motion-safe:group-hover/preview:scale-110">
                  <Icon aria-hidden="true" className={cn("size-4", active && preview.loading && "motion-safe:animate-spin")} />
                </span>
              </button>
            </div>
          )
        })}
      </div>
      {voices.length > 0 && <p className="mt-2 text-xs text-muted-foreground">AI-generated reference samples</p>}
      <p role="status" className={cn("text-sm text-muted-foreground", message && "mt-1")}>{message}</p>
    </fieldset>
  )
}

function Choice({
  name,
  label,
  checked,
  onChange,
}: {
  name: string
  label: string
  checked: boolean
  onChange: () => void
}) {
  return (
    <label className={cn(styles.option, "flex min-h-[42px] min-w-24 flex-1 items-center justify-center rounded-lg border px-3 py-2 text-center text-sm")}>
      <input className="sr-only" type="radio" name={name} checked={checked} onChange={onChange} />
      {label}
    </label>
  )
}
export function newCharacter(assets: Assets): Character {
  return {
    id: crypto.randomUUID(),
    revision: 1,
    name: "",
    voice_key: assets.voices[0]?.key ?? "maya",
    portrait_key: "initials",
    default_difficulty: assets.difficulties[0] ?? "introductory",
    attitude: assets.attitudes[0] ?? "open",
    delivery: "Speak naturally in everyday language.",
  }
}
