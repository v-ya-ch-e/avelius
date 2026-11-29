"use client"

import { useRef, useState, type FormEvent } from "react"
import { StudioThemeToggle } from "@/components/studio-theme"
import { StudioWordmark } from "@/components/studio-wordmark"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

export function StudioLegacySignIn({ onSignIn, onBack, sessionError, onRetrySession, localAccountUrl }: {
  onSignIn: (credential: string) => Promise<void>
  onBack?: () => void
  sessionError?: string
  onRetrySession?: () => void
  localAccountUrl?: string
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const submitted = useRef(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const credential = String(new FormData(event.currentTarget).get("credential") ?? "").trim()
    if (!credential || submitted.current) return
    submitted.current = true
    setBusy(true)
    setError("")
    try {
      await onSignIn(credential)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Workspace unavailable.")
    } finally {
      submitted.current = false
      setBusy(false)
    }
  }
  return <div className="min-h-dvh bg-background">
    <header className="flex min-h-16 items-center justify-between gap-3 border-b bg-sidebar px-4 py-2 sm:px-6">
      <StudioWordmark />
      <StudioThemeToggle />
    </header>
    <main className="mx-auto flex min-h-[min(680px,78dvh)] max-w-[520px] items-center px-5">
      <section className="w-full rounded-[24px] border bg-card p-7 sm:p-9" data-studio-enter>
        <h1 className="text-[32px] font-medium leading-tight">Team credential sign-in</h1>
        <p className="mt-3 text-muted-foreground">Enter your team-issued educator credential to open Case Studio.</p>
        {localAccountUrl && <p className="mt-3 text-muted-foreground">
          <a className="text-primary underline underline-offset-4" href={localAccountUrl}>Open local HTTPS Studio</a>
          {" to sign in with email or create an account."}
        </p>}
        <form className="mt-7 grid gap-3" onSubmit={event => void submit(event)} aria-busy={busy || undefined}>
          <Label htmlFor="educator-credential">Educator credential</Label>
          <Input id="educator-credential" name="credential" type="password" autoComplete="off"
            autoCapitalize="none" spellCheck={false} disabled={busy} required />
          {(error || sessionError) && <p role="alert" className="text-sm text-destructive">{error || sessionError}</p>}
          {onRetrySession && <Button type="button" variant="outline" disabled={busy} onClick={onRetrySession}>Try again</Button>}
          <Button type="submit" disabled={busy}>{busy ? "Opening workspace…" : "Open workspace"}</Button>
          {onBack && <Button type="button" variant="link" disabled={busy} onClick={onBack}>Back to account sign-in</Button>}
        </form>
      </section>
    </main>
  </div>
}
