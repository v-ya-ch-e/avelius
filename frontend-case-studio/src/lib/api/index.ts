import { z } from "zod";
import {
  assetsSchema, assignmentSchema, attemptDetailSchema, attemptPageSchema, characterSchema, detailSchema, draftViewSchema,
  pathDraftSchema, publicationSchema, statsSchema, studentResultsSchema, transcriptSchema, workspaceSchema,
  type Character, type DraftView, type PathDraft, type Publication, type Workspace,
} from "../contracts";
import { decode, positive, requireMatch, resourceId, StudioError, StudioTransport, type AccessLost } from "./http";
import { draftReadSchema, flattenCourseDraft } from "./legacy-courses";
import type { StudioAccount } from "./auth";

export { StudioError } from "./http";
export { createStudioAuthentication, type StudioAccount, type StudioLogin, type StudioRegistration } from "./auth";
export { rebaseDraft } from "./rebase";
export { useStudioRead } from "./use-studio-read";

export interface StudioObject {kind:"path"|"character";id:string}
type ObjectLost = (object: StudioObject)=>void;
export interface ResultsScope { pathId: string; publicationId: string; stepId: string | null }
export interface EvidenceScope extends ResultsScope { stepId: string }
const charactersUrl = "/v2/studio/characters";
const pathUrl = (id: string) => "/v2/studio/paths/" + resourceId(id);
const characterUrl = (id: string) => charactersUrl + "/" + resourceId(id);
const stepUrl = (s: EvidenceScope) => pathUrl(s.pathId) + "/steps/" + resourceId(s.stepId);
const cohort = (s: ResultsScope) => new URLSearchParams({publication_id: resourceId(s.publicationId)});
const inScope = (a: {path_id:string;step_id:string|null;publication_id:string|null}, s: ResultsScope) =>
  a.path_id === s.pathId && a.step_id === s.stepId && a.publication_id === s.publicationId;
const unique = (ids: string[]) => new Set(ids).size === ids.length;
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const historySchema = z.object({items:z.array(publicationSchema), next_cursor:z.string().nullable()});
const createCourseSchema = z.object({ title: z.string().trim().min(1).max(160), summary: z.string().trim().max(1000).optional() });
const inviteSchema = z.object({
  path_id: z.guid(), code: z.string().regex(/^[A-Za-z0-9_-]{32,128}$/).nullable(), publication_id: z.guid().nullable(),
});
export type CreateCourse = z.input<typeof createCourseSchema>;
export type CourseInvite = z.infer<typeof inviteSchema>;

function operationKey(key: string) {
  if (!z.guid().safeParse(key).success) throw new StudioError(422, "invalid_idempotency_key");
  return key;
}

function ambiguous(error: unknown) {
  return error instanceof StudioError && (error.status === 0 || error.status >= 500);
}
function acceptedDraft(opened: DraftView, pending: PathDraft, current: DraftView) {
  if (current.draft_revision !== opened.draft_revision + 1) return false;
  // Cases advances each changed case revision as part of the atomic draft save.
  const cases = pending.cases.map(c => {
    const base = opened.draft.cases.find(old => old.id === c.id);
    return base && !same(base, c) ? {...c, revision: c.revision + 1} : c;
  });
  const saved = {...pending, cases};
  return opened.legacyStructure && current.legacyStructure
    ? same(flattenCourseDraft(saved), flattenCourseDraft(current.draft))
    : same(saved, current.draft);
}
class EducatorClient {
  #legacyCreates = new Map<string, { input: CreateCourse; pathId: string; draft: PathDraft }>();
  #known = {path:new Set<string>(),character:new Set<string>()};
  #revocations = new Map<string,number>();
  #listRevision = {path:0,character:0};
  #accessChecks = new Map<string,Promise<void>>();
  #attemptPaths = new Map<string,string>();
  constructor(private transport: StudioTransport, private subject: string | undefined,
    private onObjectLost?: ObjectLost, private legacy = false) {}
  close() {
    this.transport.close();
    this.#known.path.clear();
    this.#known.character.clear();
    this.#revocations.clear();
    this.#attemptPaths.clear();
    this.#accessChecks.clear();
    this.#legacyCreates.clear();
  }
  private revoke(kind:StudioObject["kind"],id:string) {
    if (!this.#known[kind].delete(id)) return;
    this.#listRevision[kind]++;
    const key=kind+":"+id;
    this.#revocations.set(key,(this.#revocations.get(key) ?? 0)+1);
    if (kind === "path") for (const [attempt, path] of this.#attemptPaths) {
      if (path === id) this.#attemptPaths.delete(attempt);
    }
    this.onObjectLost?.({kind,id});
  }
  private async readObject<T>(kind:StudioObject["kind"],id:string,read:()=>Promise<T>) {
    const key=kind+":"+id;
    const opened=this.#revocations.get(key);
    try {
      const value=await read();
      if (opened!==this.#revocations.get(key)) throw new DOMException("Request superseded","AbortError");
      this.#known[kind].add(id);
      return value;
    } catch (error) {
      if (error instanceof StudioError && error.status===404 && opened===this.#revocations.get(key)) this.revoke(kind,id);
      throw error;
    }
  }
  private recheck(key:string, read:()=>Promise<unknown>) {
    const active=this.#accessChecks.get(key);
    if (active) return active;
    const check=read().then(()=>{}).finally(()=>this.#accessChecks.delete(key));
    this.#accessChecks.set(key,check);
    return check;
  }
  // A leaf can disappear independently of its path. Concurrent failures share an
  // authoritative scope check, which may outlive the individual navigation request.
  private async scoped<T>(pathId:string, request:()=>Promise<T>, usesCharacters=false) {
    const opened=this.#revocations.get("path:"+pathId);
    const rosterRevision=this.#listRevision.character;
    try {
      const result=await request();
      if (opened !== this.#revocations.get("path:"+pathId) ||
        (usesCharacters && rosterRevision !== this.#listRevision.character)) {
        throw new DOMException("Workspace access changed","AbortError");
      }
      return result;
    } catch (error) {
      if (error instanceof StudioError && error.status===404 && error.code!=="invalid_id" &&
          this.#known.path.has(pathId) && opened===this.#revocations.get("path:"+pathId)) {
        await this.recheck("path:"+pathId,()=>this.draft(pathId));
        if (usesCharacters) await this.recheck("characters",()=>this.characters());
      }
      throw error;
    }
  }
  private reconcileIds(kind:StudioObject["kind"],previous:Set<string>,returned:string[]) {
    const present=new Set(returned);
    previous.forEach(id=>{if(!present.has(id)) this.revoke(kind,id)});
    returned.forEach(id=>this.#known[kind].add(id));
  }
  async workspace(signal?: AbortSignal) {
    const previous=new Set(this.#known.path);
    const opened=this.#listRevision.path;
    const value = await this.transport.json("/v2/studio/paths", workspaceSchema, signal);
    requireMatch(unique([...value.paths.map(p => p.path_id), ...value.available_path_ids]) &&
      (value.current_path_id === null || value.paths.some(p => p.path_id === value.current_path_id)));
    requireMatch(this.subject === undefined || value.educator_id === this.subject);
    this.subject = value.educator_id;
    if (opened!==this.#listRevision.path) throw new DOMException("Workspace access changed","AbortError");
    this.reconcileIds("path",previous,value.paths.map(p=>p.path_id));
    return value;
  }
  assets(signal?: AbortSignal) { return this.transport.json("/v2/studio/assets", assetsSchema, signal); }
  async characters(signal?: AbortSignal) {
    const previous=new Set(this.#known.character);
    const opened=this.#listRevision.character;
    const rows = await this.transport.json(charactersUrl, characterSchema.array(), signal);
    requireMatch(unique(rows.map(c => c.id)));
    if (opened!==this.#listRevision.character) throw new DOMException("Character access changed","AbortError");
    this.reconcileIds("character",previous,rows.map(c=>c.id));
    return rows;
  }
  private async getCharacter(id: string, signal?: AbortSignal) {
    const value = await this.transport.json(characterUrl(id), characterSchema, signal);
    requireMatch(value.id === id);
    return value;
  }
  character(id:string,signal?:AbortSignal) {
    return this.readObject("character",id,()=>this.getCharacter(id,signal));
  }
  draft(pathId: string, signal?: AbortSignal) {
    return this.readObject("path",pathId,async()=>{
      const value = await this.transport.json(pathUrl(pathId) + "/draft", draftReadSchema, signal);
      const lessonIds = new Set(value.draft.lessons.map(l => l.id));
      requireMatch(value.path_id === pathId && unique(value.draft.steps.map(s => s.id)) &&
        unique(value.draft.cases.map(c => c.id)) && lessonIds.size === value.draft.lessons.length &&
        value.draft.steps.every(step => lessonIds.has(step.lesson_id)));
      return value;
    });
  }
  async createCourse(input: CreateCourse, idempotencyKey: string, signal?: AbortSignal) {
    const course = decode(createCourseSchema, input, true);
    const key = operationKey(idempotencyKey);
    if (this.legacy) return this.createLegacyCourse(course, key, signal);
    const saved = await this.transport.json("/v2/studio/paths", draftViewSchema, signal, "POST", course, key);
    requireMatch(saved.draft_revision === 1 && saved.current_publication_id === null &&
      saved.draft.title === course.title && saved.draft.description === (course.summary ?? ""));
    this.#known.path.add(saved.path_id);
    return saved;
  }
  private async createLegacyCourse(input: CreateCourse, key: string, signal?: AbortSignal) {
    let candidate = this.#legacyCreates.get(key);
    if (candidate && !same(candidate.input, input)) throw new StudioError(409, "idempotency_conflict");
    if (!candidate) {
      const [pathId] = (await this.workspace(signal)).available_path_ids;
      if (!pathId) throw new StudioError(409, "no_unused_course_slot", [], undefined, undefined,
        "This credential has no unused course slot. Ask your team for a credential with another course ID.");
      const lessonId = crypto.randomUUID();
      candidate = { input, pathId, draft: {
        schema_version: 2, title: input.title, description: input.summary ?? "", cases: [],
        lessons: [{ id: lessonId, title: "General practice" }],
        steps: [{ id: crypto.randomUUID(), lesson_id: lessonId, mode: "exam", title: "Final patient call",
          topic: "Final patient call", task: "Begin a conversation with the assigned patient.",
          estimated_minutes: 5, case_id: null, character_id: null, character_revision: null,
          difficulty_override: null, objectives: [] }],
      } };
      this.#legacyCreates.set(key, candidate);
    }
    const { pathId, draft } = candidate;
    const confirm = (saved: DraftView) => saved.path_id === pathId && saved.draft_revision === 1 &&
      saved.current_publication_id === null && same(saved.draft, draft);
    try {
      const saved = await this.transport.json(pathUrl(pathId) + "/draft", draftViewSchema, signal, "PUT",
        { base_revision: 0, draft });
      requireMatch(confirm(saved));
      this.#known.path.add(pathId);
      return saved;
    } catch (error) {
      if (!ambiguous(error) && !(error instanceof StudioError && error.status === 409)) throw error;
      try {
        const saved = await this.draft(pathId, signal);
        if (confirm(saved)) return saved;
      } catch (lookup) {
        if (!(lookup instanceof StudioError && lookup.status === 404)) throw lookup;
      }
      throw error;
    }
  }
  async invite(pathId: string, signal?: AbortSignal) {
    const invite = await this.scoped(pathId, () => this.transport.json(pathUrl(pathId) + "/invite", inviteSchema, signal));
    requireMatch(invite.path_id === pathId);
    return invite;
  }
  async writeInvite(pathId: string, action: "create" | "replace", idempotencyKey: string, signal?: AbortSignal) {
    const invite = await this.scoped(pathId, () => this.transport.json(pathUrl(pathId) + "/invite", inviteSchema, signal,
      "POST", { action }, operationKey(idempotencyKey)));
    requireMatch(invite.path_id === pathId && invite.code !== null);
    return invite;
  }
  async saveDraft(opened: DraftView, pending: PathDraft, signal?: AbortSignal) {
    let draft: PathDraft;
    try { draft = decode(pathDraftSchema, pending, true); }
    catch (error) {
      if (!(error instanceof StudioError)) throw error;
      throw new StudioError(422, error.code, error.fields.map(field => ({...field, path:"/draft" + field.path})));
    }
    const path = pathUrl(opened.path_id) + "/draft";
    const wire = opened.legacyStructure ? flattenCourseDraft(draft) : draft;
    try {
      const value = await this.transport.json(path, draftReadSchema, signal, "PUT",
        {base_revision: opened.draft_revision, draft: wire});
      requireMatch(value.path_id === opened.path_id && acceptedDraft(opened, draft, value));
      return value;
    } catch (error) {
      if (error instanceof StudioError && error.status===404) {
        // This PUT also checks every assigned character. Determine which grant was lost.
        try {
          await this.draft(opened.path_id,signal);
          await this.characters(signal);
        } catch (checking) {
          // A 404 from the write is already authoritative for at least one input.
          // Hide this editor if the service is offline before we can narrow the denial.
          if (checking instanceof StudioError && (checking.status===0 || checking.status>=500)) this.revoke("path",opened.path_id);
          throw checking;
        }
        throw error;
      }
      if (!ambiguous(error) && !(error instanceof StudioError && error.status === 409)) throw error;
      const head = await this.draft(opened.path_id, signal);
      if (acceptedDraft(opened, draft, head)) return head;
      if (head.draft_revision !== opened.draft_revision) {
        throw new StudioError(409, "stale_revision", [], head.draft_revision);
      }
      throw error;
    }
  }
  async saveCharacter(pending: Character, isNew: boolean, signal?: AbortSignal) {
    const body = decode(characterSchema, pending, true);
    const targetRevision = isNew ? 1 : body.revision + 1;
    const expected = {...body, revision: targetRevision};
    try {
      const value = await this.transport.json(isNew ? charactersUrl : characterUrl(body.id),
        characterSchema, signal, isNew ? "POST" : "PUT", body);
      requireMatch(same(value, expected));
      this.#known.character.add(value.id);
      return value;
    } catch (error) {
      if (!isNew && error instanceof StudioError && error.status===404) this.revoke("character",body.id);
      if (!ambiguous(error) && !(error instanceof StudioError && error.status === 409)) throw error;
      try {
        const head = isNew ? await this.getCharacter(body.id,signal) : await this.character(body.id, signal);
        if (same(head, expected)) return head;
        if (head.revision !== body.revision || isNew) throw new StudioError(409, "stale_revision", [], head.revision);
      } catch (lookup) {
        if (!(isNew && lookup instanceof StudioError && lookup.status === 404)) throw lookup;
      }
      throw error;
    }
  }
  async assignment(pathId: string, stepId: string, revision: number, signal?: AbortSignal) {
    const path = pathUrl(pathId) + "/steps/" + resourceId(stepId) + "/assignment?draft_revision=" + positive(revision);
    const value = await this.scoped(pathId,()=>this.transport.json(path,assignmentSchema,signal),true);
    requireMatch(value.draft_revision === revision && value.brief.step_id === stepId &&
      value.brief.path_id === pathId && value.brief.publication_id === null);
    return value;
  }
  private async history(pathId: string, query: URLSearchParams, signal?: AbortSignal) {
    const url=pathUrl(pathId) + "/publications?" + query;
    const page = await this.scoped(pathId,()=>this.transport.json(url,historySchema,signal));
    requireMatch(page.items.every(p => p.path_id === pathId));
    return page;
  }
  async publications(pathId: string, signal?: AbortSignal) {
    const result: Publication[] = [];
    const seen = new Set<string>();
    const query = new URLSearchParams({limit:"100"});
    for (;;) {
      const page = await this.history(pathId, query, signal);
      result.push(...page.items);
      if (page.next_cursor === null) break;
      requireMatch(!seen.has(page.next_cursor) && page.items.length > 0);
      seen.add(page.next_cursor);
      query.set("cursor", page.next_cursor);
    }
    requireMatch(unique(result.map(p => p.publication_id)));
    return result;
  }
  async publish(pathId: string, revision: number, signal?: AbortSignal) {
    positive(revision);
    try {
      const value = await this.scoped(pathId,()=>this.transport.json(pathUrl(pathId) + "/publications", publicationSchema,
        signal, "POST", {draft_revision: revision}),true);
      requireMatch(value.path_id === pathId && value.draft_revision === revision);
      return value;
    } catch (error) {
      if (!ambiguous(error)) throw error;
      const history = await this.history(pathId, new URLSearchParams({draft_revision:String(revision)}), signal);
      if (!history.items.length) throw error;
      requireMatch(history.items.length === 1 && history.items[0].draft_revision === revision);
      return history.items[0];
    }
  }
  async stats(scope: EvidenceScope, signal?: AbortSignal) {
    const url=stepUrl(scope) + "/stats?" + cohort(scope);
    const value = await this.scoped(scope.pathId,()=>this.transport.json(url,statsSchema,signal));
    requireMatch(inScope(value, scope));
    return value;
  }
  async studentResults(scope: ResultsScope, cursor: string | null = null, signal?: AbortSignal) {
    const query = cohort(scope);
    if (scope.stepId !== null) query.set("step_id", resourceId(scope.stepId));
    if (cursor !== null) query.set("cursor", cursor);
    const url = pathUrl(scope.pathId) + "/results?" + query;
    const value = await this.scoped(scope.pathId, () => this.transport.json(url, studentResultsSchema, signal));
    const stepIds = value.steps.map(step => step.step_id);
    requireMatch(inScope(value, scope) &&
      unique(stepIds) && unique(value.items.map(student => student.student_id)) &&
      (scope.stepId === null || stepIds.includes(scope.stepId)) &&
      value.items.every(({latest_attempt: attempt}) => !attempt ||
        (stepIds.includes(attempt.step_id) && (scope.stepId === null || attempt.step_id === scope.stepId))));
    return value;
  }
  async attempts(scope: EvidenceScope, cursor: string | null = null, signal?: AbortSignal) {
    const query = cohort(scope);
    if (cursor !== null) query.set("cursor", cursor);
    const url=stepUrl(scope) + "/attempts?" + query;
    const value = await this.scoped(scope.pathId,()=>this.transport.json(url,attemptPageSchema,signal));
    requireMatch(value.items.every(a => inScope(a, scope) && (a.mode === "practice" || a.mode === "exam")) &&
      unique(value.items.map(a => a.id)));
    return value;
  }
  async detail(scope: EvidenceScope, attemptId: string, signal?: AbortSignal) {
    const url=stepUrl(scope) + "/attempts/" + resourceId(attemptId) + "?" + cohort(scope);
    const value = await this.scoped(scope.pathId,()=>this.transport.json(url,detailSchema,signal));
    const {attempt, pin, review} = value;
    requireMatch(attempt.id === attemptId && inScope(attempt, scope) && inScope(pin, scope) &&
      attempt.draft_revision === pin.draft_revision && (attempt.mode === "practice" || attempt.mode === "exam"));
    requireMatch(review === null || (attempt.phase === "ended" && attempt.review_status === "available" &&
      review.transcript_revision === attempt.transcript_revision));
    this.#attemptPaths.set(attemptId,scope.pathId);
    return value;
  }
  async transcript(attemptId: string, revision: number, signal?: AbortSignal) {
    if (!Number.isSafeInteger(revision) || revision < 0) throw new StudioError(422, "invalid_revision");
    const url="/v2/attempts/" + resourceId(attemptId) + "/transcript?revision=" + revision;
    const pathId=this.#attemptPaths.get(attemptId);
    const read=()=>this.transport.json(url,transcriptSchema,signal);
    const value = pathId ? await this.scoped(pathId,read) : await read();
    requireMatch(value.attempt_id === attemptId && value.revision === revision && unique(value.turns.map(t => t.id)));
    return value;
  }
  async retryReview(scope: EvidenceScope, attemptId: string, signal?: AbortSignal) {
    const before = await this.detail(scope, attemptId, signal);
    if (before.attempt.review_status !== "failed") throw new StudioError(409, "review_ineligible", [], undefined,
      undefined, "Refresh the current assessment before requesting another review.");
    const result = await this.scoped(scope.pathId,()=>this.transport.json("/v2/attempts/" + resourceId(attemptId) + "/review/retry",
      attemptDetailSchema, signal, "POST"));
    requireMatch(result.attempt.id === attemptId && inScope(result.attempt, scope));
    return this.detail(scope, attemptId, signal);
  }
}
export type StudioApi = EducatorClient;
type WorkspaceOptions = {
  signal?: AbortSignal; onAccessLost?: AccessLost; onObjectLost?: ObjectLost; isCurrent?: () => boolean;
};

export function openStudio(account: StudioAccount, options: WorkspaceOptions = {}) {
  return openWorkspace(options, account.subject);
}

export function openLegacyStudio(token: string, options: WorkspaceOptions = {}) {
  return openWorkspace(options, undefined, token);
}

async function openWorkspace(options: WorkspaceOptions, subject?: string, legacyToken?: string):
    Promise<{api: StudioApi; workspace: Workspace}> {
  const api = new EducatorClient(new StudioTransport({
    onAccessLost: status => options.onAccessLost?.(status), isCurrent: options.isCurrent,
  }, legacyToken), subject, options.onObjectLost, legacyToken !== undefined);
  try {
    return {api, workspace:await api.workspace(options.signal)};
  } catch (error) {
    api.close();
    if (error instanceof StudioError && error.status === 404) throw new StudioError(503, "studio_unavailable");
    throw error;
  }
}
