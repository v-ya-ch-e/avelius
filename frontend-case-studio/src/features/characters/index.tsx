"use client"

import Image from "next/image"
import { Check, ChevronDown, ChevronUp, Info } from "lucide-react"
import { Select } from "radix-ui"
import { useEffect, useState } from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { EditorSheet } from "@/components/editor-sheet"
import { cn } from "@/lib/utils"
import { characterSchema, type Assets, type Character, type Difficulty } from "@/lib/contracts"

export const titleCase = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
const portraits = new Set(["daniel-v1", "leyla-v1", "mara-v1", "jonas-v1", "eva-v1"])
export function Portrait({
  name,
  portraitKey,
  size = 48,
}: {
  name: string
  portraitKey: string
  size?: number
}) {
  const [failed, setFailed] = useState<string>()
  if (portraits.has(portraitKey) && failed !== portraitKey)
    return (
      <Image
        unoptimized
        src={`/design/${portraitKey}.png`}
        alt={name}
        width={size}
        height={size}
        className="shrink-0 rounded-full object-cover"
        onError={() => setFailed(portraitKey)}
      />
    )
  return (
    <span
      role="img"
      aria-label={name}
      style={{ width: size, height: size }}
      className="inline-grid shrink-0 place-items-center rounded-full bg-accent text-sm font-medium"
    >
      {name
        .trim()
        .split(/\s+/u)
        .slice(0, 2)
        .map((n) => n[0])
        .join("")
        .toUpperCase() || "?"}
    </span>
  )
}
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
            className="relative flex w-[98px] cursor-pointer flex-col items-center gap-2 rounded-xl px-1 py-2 text-center text-sm transition-colors hover:bg-accent/60 has-checked:bg-accent has-checked:[&>img]:ring-2 has-checked:[&>img]:ring-mint has-checked:[&>img]:ring-offset-2 has-checked:[&>img]:ring-offset-card has-focus-visible:ring-2 has-focus-visible:ring-ring"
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
              <span aria-hidden="true" className="absolute right-2 top-1 text-mint">
                ✓
              </span>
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
            className="flex min-h-[72px] cursor-pointer items-center gap-3 rounded-[22px] border bg-secondary p-3 text-sm transition-colors hover:bg-accent/60 has-checked:bg-accent has-checked:border-ring has-focus-visible:ring-2 has-focus-visible:ring-ring"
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
export function CharacterGrid({
  characters,
  assets,
  onEdit,
  focusId,
}: {
  characters: Character[]
  assets: Assets
  onEdit: (c: Character) => void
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
        {characters.map((c) => (
          <Card
            key={c.id}
            className="min-h-[170px] gap-4 rounded-[24px] border bg-secondary p-4 shadow-none"
          >
            <div className="flex items-center gap-4 border-b pb-3">
              <Portrait name={c.name} portraitKey={c.portrait_key} />
              <h2 className="min-w-0 flex-1 break-words text-xl font-medium">{c.name}</h2>
              <Button
                id={"edit-character-" + c.id}
                variant="secondary"
                size="icon"
                className="bg-accent"
                onClick={() => onEdit(c)}
                aria-label={`Edit ${c.name}`}
              >
                <Glyph name="edit" size={16} />
              </Button>
            </div>
            <div className="flex flex-wrap content-start gap-2">
              {[
                [assets.voices.find((v) => v.key === c.voice_key)?.label ?? "Voice unavailable", "mic"],
                [titleCase(c.attitude), "attitude"],
                [titleCase(c.default_difficulty), "difficulty"],
              ].map(([label, glyph]) => (
                <Badge
                  key={glyph}
                  variant="secondary"
                  className="h-7 gap-1 rounded-full bg-accent px-2 font-normal"
                >
                  <Glyph name={glyph} size={14} />
                  {label}
                </Badge>
              ))}
            </div>
          </Card>
        ))}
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
    if (!assets.voices.some((v) => v.key === value.voice_key)) {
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
        <fieldset id="character-voice">
          <legend>Voice</legend>
          <p className="my-2 rounded-xl border px-4 py-2">
            {assets.voices.find((v) => v.key === value.voice_key)?.label ?? "Voice unavailable"}
          </p>
          <div className="flex flex-wrap gap-2">
            {assets.voices.map((v) => (
              <Choice
                key={v.key}
                name="voice"
                label={v.label}
                checked={value.voice_key === v.key}
                onChange={() => change("voice_key", v.key)}
              />
            ))}
          </div>
        </fieldset>
        <fieldset id="character-attitude">
          <legend>Attitude</legend>
          <p className="my-2 rounded-xl border px-4 py-2">{titleCase(value.attitude)}</p>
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
            <Select.Root value={value.portrait_key} disabled={busy} onValueChange={(key) => change("portrait_key", key)}>
              <Select.Trigger id="portrait" className="flex min-h-10 w-full items-center justify-between gap-3 rounded-md border bg-secondary px-3 py-2 text-left text-sm disabled:opacity-50">
                <Select.Value />
                <Select.Icon asChild><ChevronDown aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" /></Select.Icon>
              </Select.Trigger>
              <Select.Portal>
                <Select.Content position="popper" sideOffset={6}
                  className="z-50 max-h-[var(--radix-select-content-available-height)] w-[var(--radix-select-trigger-width)] overflow-hidden rounded-md border bg-popover text-popover-foreground shadow-md">
                  <Select.ScrollUpButton className="flex justify-center py-1"><ChevronUp aria-hidden="true" className="size-4" /></Select.ScrollUpButton>
                  <Select.Viewport className="p-1.5">
                    {!assets.portraits.some((p) => p.key === value.portrait_key) &&
                      <PortraitOption value={value.portrait_key}>Current portrait</PortraitOption>}
                    {assets.portraits.map((p) => <PortraitOption key={p.key} value={p.key}>{p.label}</PortraitOption>)}
                  </Select.Viewport>
                  <Select.ScrollDownButton className="flex justify-center py-1"><ChevronDown aria-hidden="true" className="size-4" /></Select.ScrollDownButton>
                </Select.Content>
              </Select.Portal>
            </Select.Root>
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

function PortraitOption({ value, children }: { value: string; children: string }) {
  return (
    <Select.Item value={value} className="relative flex min-h-9 cursor-default items-center rounded-sm py-2 pl-3 pr-9 text-sm outline-none data-highlighted:bg-accent">
      <Select.ItemText>{children}</Select.ItemText>
      <Select.ItemIndicator className="absolute right-3"><Check aria-hidden="true" className="size-4" /></Select.ItemIndicator>
    </Select.Item>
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
    <label className="flex min-h-[42px] flex-1 cursor-pointer items-center justify-center rounded-lg border px-3 py-1 text-sm has-checked:bg-accent has-checked:border-ring has-focus-visible:ring-2 has-focus-visible:ring-ring">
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
