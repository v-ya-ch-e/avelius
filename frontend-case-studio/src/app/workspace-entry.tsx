"use client"

import Link from "next/link"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet"

export function WorkspaceEntry({ title }: { title: string }) {
  return (
    <main className="mx-auto min-h-screen max-w-5xl px-6 py-12">
      <header className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl font-medium">{title}</h1>
        <Sheet>
          <SheetTrigger asChild><Button variant="outline">Workspace navigation</Button></SheetTrigger>
          <SheetContent aria-describedby={undefined}>
            <SheetHeader><SheetTitle>Case Studio</SheetTitle></SheetHeader>
            <nav aria-label="Workspace" className="grid gap-4 p-6">
              <Link href="/paths/">Learning paths</Link>
              <Link href="/characters/">Characters</Link>
            </nav>
          </SheetContent>
        </Sheet>
      </header>
      <p role="status" className="text-muted-foreground">Educator access is required to open this workspace.</p>
    </main>
  )
}
