"use client"

import { Check, ChevronDown, ChevronUp } from "lucide-react"
import { Select } from "radix-ui"
import type { KeyboardEvent, ReactNode } from "react"
import { cn } from "@/lib/utils"
import { Button } from "./button"

type Option<Value extends string> = { value: Value; label: string }

// Radix reserves the empty string for its placeholder. Forms can still offer it as a selectable value.
const optionKey = (value: string) => `option:${value}`

function moveInGrid(event: KeyboardEvent<HTMLElement>, columns: number) {
  const { key } = event
  if (key !== "ArrowLeft" && key !== "ArrowRight" && key !== "ArrowUp" && key !== "ArrowDown") return
  const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('[role="option"]'))
  const index = items.findIndex(item => item === document.activeElement)
  if (index < 0) return

  event.preventDefault()
  const offset = key === "ArrowLeft" ? -1 : key === "ArrowRight" ? 1 : key === "ArrowUp" ? -columns : columns
  const target = index + offset
  if ((key === "ArrowLeft" || key === "ArrowRight") && Math.floor(target / columns) !== Math.floor(index / columns)) return
  items[target]?.focus()
}

export function SelectField<Value extends string>({ id, options, value, onValueChange, placeholder = "Select an option",
  disabled, className, renderOption, gridColumns }: {
  id: string
  options: readonly Option<Value>[]
  value?: Value
  onValueChange: (value: Value) => void
  placeholder?: string
  disabled?: boolean
  className?: string
  renderOption?: (option: Option<Value>, location: "trigger" | "menu") => ReactNode
  gridColumns?: number
}) {
  const selected = options.find(option => option.value === value)
  const renderLabel = (option: Option<Value>, location: "trigger" | "menu") => renderOption
    ? <><span className="sr-only">{option.label}</span>{renderOption(option, location)}</>
    : <span className="line-clamp-2 min-w-0 wrap-anywhere">{option.label}</span>

  return <Select.Root value={selected ? optionKey(selected.value) : ""} disabled={disabled || options.length === 0}
    onValueChange={key => {
      const option = options.find(item => optionKey(item.value) === key)
      if (option) onValueChange(option.value)
    }}>
    <Select.Trigger asChild>
      <Button id={id} type="button" variant="outline"
        className={cn("group/select w-full min-w-0 justify-between bg-secondary px-3 text-left font-normal data-placeholder:text-muted-foreground data-[state=open]:border-ring", className)}>
        <span className="min-w-0 truncate"><Select.Value placeholder={placeholder}>
          {selected && (renderOption ? renderLabel(selected, "trigger") : selected.label)}
        </Select.Value></span>
        <Select.Icon asChild>
          <ChevronDown aria-hidden="true" className="size-4 text-muted-foreground transition-transform group-data-[state=open]/select:rotate-180 motion-reduce:transition-none" />
        </Select.Icon>
      </Button>
    </Select.Trigger>
    <Select.Portal>
      <Select.Content position="popper" align="start" sideOffset={6} collisionPadding={12}
        aria-describedby={gridColumns ? `${id}-keyboard` : undefined}
        onKeyDown={gridColumns ? event => moveInGrid(event, gridColumns) : undefined}
        className={cn("z-[60] max-h-[min(22rem,var(--radix-select-content-available-height))] max-w-[var(--radix-select-content-available-width)] overflow-hidden rounded-lg border bg-popover text-popover-foreground shadow-lg",
          gridColumns ? "w-64" : "w-[var(--radix-select-trigger-width)]")}>
        {gridColumns && <span id={`${id}-keyboard`} className="sr-only">Use the arrow keys to move between options.</span>}
        <Select.ScrollUpButton className="flex justify-center py-1.5 text-muted-foreground">
          <ChevronUp aria-hidden="true" className="size-4" />
        </Select.ScrollUpButton>
        <Select.Viewport className={gridColumns ? "grid gap-1 p-2" : "p-1"}
          style={gridColumns ? { gridTemplateColumns: `repeat(${gridColumns}, minmax(0, 1fr))` } : undefined}>
          {options.map(option => (
            <Select.Item key={option.value} value={optionKey(option.value)} textValue={option.label}
              className={cn("relative flex min-h-10 cursor-pointer items-center rounded-md text-sm outline-none transition-colors data-highlighted:bg-accent data-[state=checked]:font-medium",
                gridColumns ? "min-h-14 justify-center border border-transparent p-1 data-highlighted:border-ring data-[state=checked]:bg-accent" : "py-2 ps-3 pe-9")}>
              <Select.ItemText>{renderLabel(option, "menu")}</Select.ItemText>
              <Select.ItemIndicator className={cn("absolute text-(--link)",
                gridColumns ? "end-0.5 top-0.5 grid size-5 place-items-center rounded-full bg-popover" : "end-3")}>
                <Check aria-hidden="true" className={gridColumns ? "size-3" : "size-4"} />
              </Select.ItemIndicator>
            </Select.Item>
          ))}
        </Select.Viewport>
        <Select.ScrollDownButton className="flex justify-center py-1.5 text-muted-foreground">
          <ChevronDown aria-hidden="true" className="size-4" />
        </Select.ScrollDownButton>
      </Select.Content>
    </Select.Portal>
  </Select.Root>
}
