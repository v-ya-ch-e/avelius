import { StudioError } from "../../lib/api/http"
import type { StudioRegistration } from "../../lib/api/auth"

export type AuthMode = "login" | "register"
type AuthField = keyof StudioRegistration
export type AuthProblem = {
  fields: Partial<Record<AuthField, string>>
  message?: string
  retryAt?: number
}

const characters = (value: string) => [...value].length
const minimumPasswordLength = 8

export function registrationPasswordChecks(value: string) {
  const password = value.normalize("NFC")
  return [
    { label: `${minimumPasswordLength}+ characters`, met: characters(password) >= minimumPasswordLength },
    { label: "1 letter", met: /\p{L}/u.test(password) },
    { label: "1 digit", met: /\p{Nd}/u.test(password) },
  ]
}

export function readAuthForm(form: FormData) {
  return {
    display_name: String(form.get("display_name") ?? "").trim(),
    email: String(form.get("email") ?? "").trim(),
    password: String(form.get("password") ?? ""),
  }
}

export function validateAuthForm(values: StudioRegistration, mode: AuthMode): AuthProblem | null {
  const fields: AuthProblem["fields"] = {}
  if (mode === "register" && (!values.display_name || characters(values.display_name.normalize("NFC")) > 160)) {
    fields.display_name = "Enter a name of up to 160 characters."
  }
  if (!/^[^\s@]+@[^\s@]+$/u.test(values.email) || characters(values.email) > 320) {
    fields.email = "Enter a valid email address."
  }
  if (!values.password) {
    fields.password = "Enter your password."
  } else if (mode === "register" && registrationPasswordChecks(values.password).some(check => !check.met)) {
    fields.password = `Use at least ${minimumPasswordLength} characters, including one letter and one digit.`
  }
  return Object.keys(fields).length ? { fields } : null
}

export function authenticationProblem(error: unknown, mode: AuthMode): AuthProblem {
  if (!(error instanceof StudioError)) return { fields: {}, message: "Could not connect to Case Studio. Try again." }
  if (error.status === 401 && mode === "login") return { fields: {}, message: "Check your email and password." }
  if (error.code === "email_unavailable" && mode === "register") {
    return { fields: { email: "This email is unavailable." } }
  }
  if (error.status === 429) return {
    fields: {}, message: "Too many attempts. Wait a moment and try again.", retryAt: error.retryAt,
  }
  if (error.status === 422) {
    const fields: AuthProblem["fields"] = {}
    for (const issue of error.fields) {
      if (issue.path === "/email") fields.email ??= issue.message
      if (issue.path === "/password") fields.password ??= issue.message
      if (issue.path === "/display_name" && mode === "register") fields.display_name ??= issue.message
    }
    if (Object.keys(fields).length) return { fields }
  }
  return { fields: {}, message: error.message }
}
