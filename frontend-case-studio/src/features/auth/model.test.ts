import { describe, expect, it } from "vitest"
import { StudioError } from "../../lib/api/http"
import { authenticationProblem, passwordHint, readAuthForm, validateAuthForm } from "./model"

const values = {
  display_name: "Fictional Educator",
  email: "sample@example.test",
  password: "  fictional credentials  ",
}

describe("Studio authentication forms", () => {
  it("trims identity fields while preserving the exact password, including whitespace", () => {
    const form = new FormData()
    form.set("display_name", `  ${values.display_name}  `)
    form.set("email", `  ${values.email}  `)
    form.set("password", values.password)
    expect(readAuthForm(form)).toEqual(values)
  })

  it("uses registration password length rules without applying them to login", () => {
    const invalid = { ...values, display_name: "", email: "missing-at", password: "short" }
    expect(validateAuthForm(invalid, "register")).toEqual({
      fields: { display_name: "Enter a name of up to 160 characters.", email: "Enter a valid email address.", password: passwordHint },
    })
    expect(validateAuthForm({ ...values, password: "short" }, "login")).toBeNull()
    expect(validateAuthForm({ ...values, password: "🐈".repeat(256) }, "register")).toBeNull()
    expect(validateAuthForm({ ...values, password: "a\u0301".repeat(14) }, "register")?.fields.password).toBe(passwordHint)
  })

  it("keeps login failures generic and uses field-specific signup feedback", () => {
    expect(authenticationProblem(new StudioError(401), "login").message).toBe("Check your email and password.")
    expect(authenticationProblem(new StudioError(409, "email_unavailable"), "register").fields).toEqual({
      email: "This email is unavailable.",
    })
    expect(authenticationProblem(new StudioError(422, "invalid_fields", [
      { path: "/password", code: "common_password", message: "Choose a less common password." },
    ]), "register").fields).toEqual({ password: "Choose a less common password." })
    expect(authenticationProblem(new StudioError(429, "rate_limited", [], undefined, 20_000), "login").retryAt).toBe(20_000)
  })
})
