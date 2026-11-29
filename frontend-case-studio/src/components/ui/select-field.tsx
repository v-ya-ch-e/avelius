"use client"

import { Check, ChevronDown, ChevronUp } from "lucide-react"
import { Select } from "radix-ui"
import type { ReactNode } from "react"
import { cn } from "@/lib/utils"
import { Button } from "./button"

type Option<Value extends string> = { value: Value; label: string }

// Radix reserves the empty string for its placeholder. Forms can still offer it as a selectable value.
const optionKey = (value: string) => `option:${value}`

export function SelectField<Value extends string>({ id, options, value, onValueChange, placeholder = "Select an option",
  disabled, className, renderOption }: {
  id: string
  options: readonly Option<Value>[]
  value?: Value
  onValueChange: (value: Value) => void
  placeholder?: string
  disabled?: boolean
  className?: string
  renderOption?: (option: Option<Value>) => ReactNode
}) {
  const selected = options.find(option => option.value === value)
  const renderLabel = (option: Option<Value>) => renderOption
    ? <><span className="sr-only">{option.label}</span>{renderOption(option)}</>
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
          {selected && (renderOption ? renderLabel(selected) : selected.label)}
        </Select.Value></span>
        <Select.Icon asChild>
          <ChevronDown aria-hidden="true" className="size-4 text-muted-foreground transition-transform group-data-[state=open]/select:rotate-180 motion-reduce:transition-none" />
        </Select.Icon>
      </Button>
    </Select.Trigger>
    <Select.Portal>
      <Select.Content position="popper" align="start" sideOffset={6} collisionPadding={12}
        className="z-[60] max-h-[min(22rem,var(--radix-select-content-available-height))] w-[var(--radix-select-trigger-width)] max-w-[var(--radix-select-content-available-width)] overflow-hidden rounded-lg border bg-popover text-popover-foreground shadow-lg">
        <Select.ScrollUpButton className="flex justify-center py-1.5 text-muted-foreground">
          <ChevronUp aria-hidden="true" className="size-4" />
        </Select.ScrollUpButton>
        <Select.Viewport className="p-1">
          {options.map(option => (
            <Select.Item key={option.value} value={optionKey(option.value)} textValue={option.label}
              className="relative flex min-h-10 cursor-pointer items-center rounded-md py-2 ps-3 pe-9 text-sm outline-none transition-colors data-highlighted:bg-accent data-[state=checked]:font-medium">
              <Select.ItemText>{renderLabel(option)}</Select.ItemText>
              <Select.ItemIndicator className="absolute end-3 text-(--link)">
                <Check aria-hidden="true" className="size-4" />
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
