import { randomUUID } from "node:crypto"
import type { Page, Route } from "@playwright/test"
import {
  characters as originals,
  workspace,
  saved,
  incomplete,
  publication,
  preview,
} from "../fixtures/studio"
import {
  characterSchema,
  pathDraftSchema,
  type DraftView,
  type Assets,
  type Publication,
} from "../../src/lib/contracts"

export const assets: Assets = {
  voices: [
    { key: "maya", label: "Maya · Warm" },
    { key: "lina", label: "Lina · Measured" },
    { key: "alex", label: "Alex · Steady" },
  ],
  portraits: [
    { key: "initials", label: "Initials" },
    { key: "mara-v1", label: "Mara Weber" },
  ],
  attitudes: ["open", "curious", "reserved", "concerned", "distracted"],
  difficulties: ["introductory", "intermediate", "challenging"],
}
export const availablePathId = "00000000-0000-0000-0000-000000008004"

export function studioFixture() {
  const paths = new Map<string, DraftView>([saved, incomplete].map((v) => [v.path_id, structuredClone(v)]))
  const roster = structuredClone(originals)
  const history: Publication[] = [structuredClone(publication)]
  const denied = { error: { code: "forbidden", message: "Educator access required.", fields: [] } }
  const requests: { path: string; method: string }[] = []
  let expire = false,
    dropPublish = false
  async function serve(route: Route) {
    const req = route.request(),
      u = new URL(req.url()),
      method = req.method(),
      p = u.pathname
    const send = (value: unknown, status = 200) =>
      route.fulfill({ json: value, status, headers: { "Cache-Control": "no-store" } })
    requests.push({ path: p, method })
    if (req.headers().authorization === "Bearer learner") return send(denied, 403)
    if (req.headers().authorization !== "Bearer educator" || expire) {
      expire = false
      return send({ error: { code: "unauthorized", fields: [] } }, 401)
    }
    if (p === "/v2/studio/paths")
      return send({
        ...workspace,
        available_path_ids: paths.has(availablePathId) ? [] : [availablePathId],
        paths: [...paths.values()].map((v) => ({
          path_id: v.path_id, title: v.draft.title, description: v.draft.description,
          practice_count: v.draft.steps.filter((s) => s.mode === "practice").length,
          exam_count: v.draft.steps.filter((s) => s.mode === "exam").length,
          status: v.current_publication_id ? "published" : "draft",
        })),
      })
    if (p === "/v2/studio/assets") return send(assets)
    if (p === "/v2/studio/characters" && method === "GET") return send(roster)
    if (p.startsWith("/v2/studio/characters") && ["POST", "PUT"].includes(method)) {
      const value = characterSchema.parse(req.postDataJSON()),
        i = roster.findIndex((c) => c.id === value.id)
      const updated = { ...value, revision: method === "PUT" ? value.revision + 1 : 1 }
      if (i === -1) roster.push(updated)
      else roster[i] = updated
      return send(updated)
    }
    const [, pathId, op] = p.match(/^\/v2\/studio\/paths\/([^/]+)\/(draft|preview|publications)$/) ?? []
    const head = paths.get(pathId)
    if (!head && pathId === availablePathId && op === "draft" && method === "PUT") {
      const body = req.postDataJSON()
      if (body.base_revision === 0) {
        const created = {path_id: pathId, draft_revision: 1, draft: pathDraftSchema.parse(body.draft),
          current_publication_id: null, checks: [{path: "/draft/steps", code: "incomplete_assignment", message: "Add at least one practice step."}]}
        paths.set(pathId, created)
        return send(created)
      }
    }
    if (!head) return send({ error: { code: "not_found", fields: [] } }, 404)
    if (op === "draft" && method === "GET") return send(head)
    if (op === "draft" && method === "PUT") {
      const body = req.postDataJSON()
      if (body.base_revision !== head.draft_revision)
        return send(
          { error: { code: "stale_revision", current_revision: head.draft_revision, fields: [] } },
          409,
        )
      head.draft_revision++
      head.draft = pathDraftSchema.parse(body.draft)
      return send(head)
    }
    if (op === "preview") {
      if (head.checks.length) return send({error:{code:"invalid_draft", message:"Complete the saved draft before continuing.", fields:head.checks}}, 422)
      return send({...preview, title:head.draft.title, steps:preview.steps.map((brief) => {
        const step = head.draft.steps.find((item) => item.id === brief.step_id)
        return step ? {...brief, title:step.title, topic:step.topic, clinical_area:step.clinical_area} : brief
      })})
    }
    if (op === "publications" && method === "GET")
      return send({
        items: history.filter(
          (v) =>
            v.path_id === pathId &&
            (!u.searchParams.has("draft_revision") ||
              v.draft_revision === Number(u.searchParams.get("draft_revision"))),
        ),
        next_cursor: null,
      })
    if (op === "publications" && method === "POST") {
      const rev = req.postDataJSON().draft_revision
      if (head.draft_revision !== rev) return send({ error: { code: "stale_revision", fields: [] } }, 409)
      let existing = history.find((v) => v.path_id === head.path_id && v.draft_revision === rev)
      if (!existing) {
        existing = {
          ...publication,
          publication_id: randomUUID(),
          draft_revision: rev,
          version_number: history.length + 1,
        }
        history.unshift(existing)
      }
      head.current_publication_id = existing.publication_id
      if (dropPublish) {
        dropPublish = false
        return route.abort("failed")
      }
      return send(existing)
    }
    return send({ error: { code: "unavailable", fields: [] } }, 503)
  }
  return {
    install: (page: Page) => page.route("**/v2/**", serve),
    requests,
    paths,
    roster,
    history,
    expireNext: () => {
      expire = true
    },
    losePublish: () => {
      dropPublish = true
    },
  }
}
export async function signIn(page: Page, credential = "educator") {
  await page.getByLabel("Educator credential").fill(credential)
  await page.getByRole("button", { name: "Open workspace" }).click()
}
