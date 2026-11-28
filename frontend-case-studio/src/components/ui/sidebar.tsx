"use client"

import type { ComponentProps } from "react"
import { PanelLeftClose, PanelLeftOpen } from "lucide-react"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

export function SidebarTrigger({ expanded, controls, onToggle }: {
  expanded: boolean
  controls: string
  onToggle: () => void
}) {
  const Icon = expanded ? PanelLeftClose : PanelLeftOpen
  return (
    <Button
      type="button" variant="ghost" size="icon" aria-controls={controls}
      aria-expanded={expanded} aria-label={expanded ? "Collapse sidebar" : "Expand sidebar"} onClick={onToggle}
    >
      <Icon aria-hidden="true" />
    </Button>
  )
}

export function SidebarNav({ className, ...props }: ComponentProps<"nav">) {
  return <nav aria-label="Workspace" className={cn("grid gap-1", className)} {...props} />
}
