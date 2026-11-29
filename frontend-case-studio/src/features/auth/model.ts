import { StudioError } from "../../lib/api/http"
import type { StudioRegistration } from "../../lib/api/auth"

export type AuthMode = "login" | "register"
type AuthField = keyof StudioRegistration
export type AuthProblem = {
  fields: Partial<Record<AuthField, string>>
  message?: string
  retryAt?: number
}

export const passwordHint = "Use 15 to 256 characters."
const characters = (value: string) => [...value].length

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
  const passwordLength = characters(values.password)
  if (mode === "register") {
    if (characters(values.password.normalize("NFC")) < 15 || passwordLength > 256) fields.password = passwordHint
  } else if (passwordLength === 0 || passwordLength > 256) {
    fields.password = passwordLength === 0 ? "Enter your password." : "Use up to 256 characters."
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
