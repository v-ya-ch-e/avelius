import { useId, type ReactNode } from "react"
import { ChevronDown } from "lucide-react"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import styles from "./scenario.module.css"

export function ScenarioField({
  id, label, value, onChange, multiline, long, hint, maxLength,
}: {
  id?: string
  label: string
  value: string
  onChange: (value: string) => void
  multiline?: boolean
  long?: boolean
  hint?: string
  maxLength?: number
}) {
  const generated = useId()
  const fieldId = id ?? generated
  const props = {
    id: fieldId, value, maxLength, "aria-describedby": hint ? `${fieldId}-hint` : undefined,
  }
  return <div className={styles.field}>
    <label className={styles.fieldLabel} htmlFor={fieldId}>{label}</label>
    {hint && <p id={`${fieldId}-hint`} className={styles.muted}>{hint}</p>}
    {multiline
      ? <Textarea {...props} data-long={long || undefined} onChange={e => onChange(e.target.value)} />
      : <Input {...props} onChange={e => onChange(e.target.value)} />}
  </div>
}

export function ScenarioItem({ id, title, meta, children }: {
  id?: string
  title: string
  meta?: string
  children: ReactNode
}) {
  return <details id={id} className={styles.item}>
    <summary>
      <span className="truncate">{title}</span>
      {meta && <span className={styles.pill}>{meta}</span>}
      <ChevronDown aria-hidden="true" size={16} />
    </summary>
    <div className={styles.itemBody}>{children}</div>
  </details>
}

export function revealNewItem(id: string) {
  requestAnimationFrame(() => {
    const row = document.getElementById(id)
    if (row instanceof HTMLDetailsElement) row.open = true
    row?.querySelector<HTMLElement>("input, textarea")?.focus()
  })
}

export function focusAfterEdit(id: string) {
  requestAnimationFrame(() => document.getElementById(id)?.focus())
}
