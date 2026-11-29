"use client"

import Image from "next/image"
import { useState } from "react"
import { SelectField } from "@/components/ui/select-field"
import type { Assets } from "@/lib/contracts"

const classicKeys = new Set(["daniel-v1", "leyla-v1", "mara-v1", "jonas-v1", "eva-v1"])
const generatedChoices = Array.from({ length: 10 }, (_, index) => {
  const number = index + 1
  return { value: `avatar-${String(number).padStart(2, "0")}-v1`, label: `Portrait ${number}` }
})
const generatedKeys = new Set(generatedChoices.map(option => option.value))

function portraitSource(key: string) {
  if (generatedKeys.has(key)) return `/design/portraits/${key}.webp`
  if (classicKeys.has(key)) return `/design/${key}.png`
}

export function Portrait({ name, portraitKey, size = 48, decorative = false }: {
  name: string
  portraitKey: string
  size?: number
  decorative?: boolean
}) {
  const [failed, setFailed] = useState<string>()
  const src = portraitSource(portraitKey)
  if (src && failed !== portraitKey) return (
    <Image unoptimized src={src} alt={decorative ? "" : name} width={size} height={size}
      loading={decorative ? "eager" : undefined}
      className="shrink-0 rounded-full bg-accent object-cover" onError={() => setFailed(portraitKey)} />
  )

  return (
    <span role={decorative ? undefined : "img"} aria-label={decorative ? undefined : name} aria-hidden={decorative || undefined}
      style={{ width: size, height: size }}
      className="inline-grid shrink-0 place-items-center rounded-full bg-accent text-sm font-medium">
      {name.trim().split(/\s+/u).slice(0, 2).map(part => part[0]).join("").toUpperCase() || "?"}
    </span>
  )
}

export function PortraitChoices({ name, value, disabled, catalogue, onChange }: {
  name: string
  value: string
  disabled: boolean
  catalogue: Assets["portraits"]
  onChange: (value: string) => void
}) {
  const catalogueChoices = [...new Set(catalogue.map(portrait => portrait.key))]
    .filter(key => classicKeys.has(key))
    .map((key, index) => ({ value: key, label: `Catalogue portrait ${index + 1}` }))
  const choices = [{ value: "initials", label: "Initials" }, ...catalogueChoices, ...generatedChoices]
  if (!choices.some(option => option.value === value)) choices.unshift({ value, label: "Current portrait" })

  return <SelectField id="portrait" className="h-14 w-fit" value={value} disabled={disabled} options={choices} gridColumns={4}
    onValueChange={onChange} renderOption={({ value: key }, location) => (
      <span className={location === "menu" ? "grid place-items-center" : "flex items-center gap-2"}>
        <Portrait name={name} portraitKey={key} size={location === "menu" && key === "initials" ? 30 : 38} decorative />
        {key === "initials" && <span aria-hidden="true" className={location === "menu" ? "text-[.625rem]" : undefined}>Initials</span>}
      </span>
    )} />
}
