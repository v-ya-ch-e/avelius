"use client"

import { Circle, CircleCheck, Eye, EyeOff } from "lucide-react"
import { useEffect, useRef, useState, type FormEvent } from "react"
import { StudioThemeToggle } from "@/components/studio-theme"
import { StudioWordmark } from "@/components/studio-wordmark"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import type { StudioLogin, StudioRegistration } from "@/lib/api"
import { authenticationProblem, readAuthForm, registrationPasswordChecks, validateAuthForm, type AuthMode, type AuthProblem } from "./model"
import styles from "./auth.module.css"

type Props = {
  onSignIn: (values: StudioLogin) => Promise<void>
  onRegister: (values: StudioRegistration) => Promise<void>
  sessionError?: string
  onRetrySession?: () => void
  onLegacyAccess?: () => void
  disabled?: boolean
}

export function StudioAuthScreen({ onSignIn, onRegister, sessionError, onRetrySession, onLegacyAccess, disabled }: Props) {
  const [mode, setMode] = useState<AuthMode>("login")
  const [email, setEmail] = useState("")
  const register = mode === "register"

  return <div className={styles.screen}>
    <header className={styles.header}>
      <StudioWordmark />
      <StudioThemeToggle />
    </header>
    <main className={styles.main}>
      <Card className={styles.card} data-studio-enter aria-labelledby="studio-auth-title">
        <h1 id="studio-auth-title" className={styles.title} tabIndex={-1}>
          {register ? "Create your educator account" : "Sign in to Case Studio"}
        </h1>
        {sessionError && <div className={styles.sessionError}>
          <p role="alert">{sessionError}</p>
          {onRetrySession && <Button type="button" variant="outline" disabled={disabled} onClick={onRetrySession}>Try again</Button>}
        </div>}
        <AuthForm key={mode} mode={mode} initialEmail={email} disabled={disabled}
          onSignIn={onSignIn} onRegister={onRegister} onLegacyAccess={onLegacyAccess} onSwitch={value => {
            setEmail(value)
            setMode(register ? "login" : "register")
          }} />
      </Card>
    </main>
  </div>
}

function AuthForm({ mode, initialEmail, disabled, onSignIn, onRegister, onLegacyAccess, onSwitch }:
  Pick<Props, "disabled" | "onSignIn" | "onRegister" | "onLegacyAccess"> & {
  mode: AuthMode
  initialEmail: string
  onSwitch: (email: string) => void
}) {
  const register = mode === "register"
  const form = useRef<HTMLFormElement>(null)
  const emailInput = useRef<HTMLInputElement>(null)
  const passwordInput = useRef<HTMLInputElement>(null)
  const inFlight = useRef(false)
  const [visiblePassword, setVisiblePassword] = useState(false)
  const [passwordChecks, setPasswordChecks] = useState(() => registrationPasswordChecks(""))
  const [submitting, setSubmitting] = useState(false)
  const [problem, setProblem] = useState<AuthProblem | null>(null)
  const [retryAt, setRetryAt] = useState<number>()
  const busy = disabled || submitting
  const fields = problem?.fields
  const passwordDescription = [register && "studio-auth-password-help", fields?.password && "studio-auth-password-error"]
    .filter(Boolean).join(" ") || undefined

  useEffect(() => {
    if (window.matchMedia("(pointer: fine)").matches) {
      form.current?.querySelector<HTMLElement>(register ? "#studio-auth-name" : "#studio-auth-email")?.focus()
    } else {
      document.getElementById("studio-auth-title")?.focus()
    }
  }, [register])

  useEffect(() => {
    if (!problem || busy) return
    const target = form.current?.querySelector<HTMLElement>("[aria-invalid=true]") ??
      form.current?.querySelector<HTMLElement>("[data-auth-error]")
    target?.focus()
  }, [busy, problem])

  useEffect(() => {
    if (retryAt === undefined) return
    const timer = window.setTimeout(() => setRetryAt(undefined), Math.max(0, retryAt - Date.now()))
    return () => window.clearTimeout(timer)
  }, [retryAt])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || inFlight.current || retryAt !== undefined) return
    const values = readAuthForm(new FormData(event.currentTarget))
    if (register) setPasswordChecks(registrationPasswordChecks(values.password))
    const invalid = validateAuthForm(values, mode)
    setProblem(invalid)
    if (invalid) return

    inFlight.current = true
    setSubmitting(true)
    setVisiblePassword(false)
    try {
      if (register) await onRegister(values)
      else await onSignIn({ email: values.email, password: values.password })
      if (passwordInput.current) passwordInput.current.value = ""
      if (register) setPasswordChecks(registrationPasswordChecks(""))
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return
      const failure = authenticationProblem(error, mode)
      setProblem(failure)
      setRetryAt(failure.retryAt)
    } finally {
      inFlight.current = false
      setSubmitting(false)
    }
  }

  return <form className={styles.form} ref={form} id={`studio-${mode}`} noValidate aria-busy={busy || undefined} onSubmit={submit}>
    <fieldset className={styles.fields} disabled={busy}>
      {register && <div className={styles.field}>
        <Label htmlFor="studio-auth-name">Name</Label>
        <Input id="studio-auth-name" name="display_name" autoComplete="name" required
          aria-invalid={Boolean(fields?.display_name) || undefined}
          aria-describedby={fields?.display_name ? "studio-auth-name-error" : undefined} />
        {fields?.display_name && <p id="studio-auth-name-error" className={styles.error}>{fields.display_name}</p>}
      </div>}
      <div className={styles.field}>
        <Label htmlFor="studio-auth-email">Email</Label>
        <Input ref={emailInput} id="studio-auth-email" name="email" type="email" autoComplete="username" autoCapitalize="none"
          spellCheck={false} defaultValue={initialEmail} required aria-invalid={Boolean(fields?.email) || undefined}
          aria-describedby={fields?.email ? "studio-auth-email-error" : undefined} />
        {fields?.email && <p id="studio-auth-email-error" className={styles.error}>{fields.email}</p>}
      </div>
      <div className={styles.field}>
        <Label htmlFor="studio-auth-password">Password</Label>
        <div className={styles.password}>
          <Input ref={passwordInput} id="studio-auth-password" name="password" type={visiblePassword ? "text" : "password"}
            autoComplete={register ? "new-password" : "current-password"} autoCapitalize="none" spellCheck={false} required
            aria-invalid={Boolean(fields?.password) || undefined}
            aria-describedby={passwordDescription}
            onChange={register ? event => setPasswordChecks(registrationPasswordChecks(event.currentTarget.value)) : undefined} />
          <Button type="button" size="icon" variant="ghost" className={styles.reveal} aria-controls="studio-auth-password"
            aria-label={visiblePassword ? "Hide password" : "Show password"} onClick={() => setVisiblePassword(value => !value)}>
            {visiblePassword ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
          </Button>
        </div>
        {register && <ul id="studio-auth-password-help" className={styles.requirements} role="list">
          {passwordChecks.map(({ label, met }) => <li key={label} data-met={met}>
            {met ? <CircleCheck aria-hidden="true" /> : <Circle aria-hidden="true" />}
            {label}<span className="sr-only">{met ? " met." : " not met."}</span>
          </li>)}
        </ul>}
        {fields?.password && <p id="studio-auth-password-error" className={styles.error}>{fields.password}</p>}
      </div>
    </fieldset>
    {problem?.message && <p role="alert" data-auth-error tabIndex={-1} className={styles.error}>{problem.message}</p>}
    <Button type="submit" disabled={busy || retryAt !== undefined} className={styles.submit}>
      {submitting ? (register ? "Creating account…" : "Signing in…") : register ? "Create account" : "Sign in"}
    </Button>
    <div className={styles.switchMode}>
      <span>{register ? "Already have an account?" : "New to Case Studio?"}</span>
      <Button type="button" variant="link" disabled={busy} onClick={() => onSwitch(emailInput.current?.value ?? "")}>
        {register ? "Sign in" : "Create account"}
      </Button>
    </div>
    {!register && onLegacyAccess && <div className={styles.legacy}>
      <Button type="button" variant="link" disabled={busy} onClick={onLegacyAccess}>Use a team credential</Button>
    </div>}
  </form>
}
