import {afterEach, beforeEach, describe, expect, it, vi} from "vitest";
import {assignment, characters, completed, examBrief, incomplete, newCharacter, publication, saved, stale, workspace} from "../../../tests/fixtures/studio";
import {createStudioAuthentication, openLegacyStudio, openStudio, rebaseDraft} from ".";
import accounts from "../../../../backend/contracts/avelius_contracts/fixtures/v2/accounts.json";
import {flattenCourseDraft} from "./legacy-courses";
import type { StudioApi } from ".";
import type { Character, DraftView } from "../contracts";

function ok<T>(value:T, status=200) {
  return Response.json(value,{status});
}
function fail(status:number, headers?:HeadersInit) {
  return Response.json({error:{code:"request_failed",fields:[],message:"hidden diagnostic"}},
    {status,headers});
}
const educator = { ...accounts.new_educator.account, role: "educator" as const };
const otherEducator = { ...accounts.unrelated_educator.account, role: "educator" as const };
const owned = { ...workspace, educator_id: educator.subject, display_name: educator.display_name };
const send = vi.fn<typeof fetch>();
let api:StudioApi;
beforeEach(async () => {
  vi.stubGlobal("window", {location: new URL("https://studio.example.invalid")});
  vi.stubGlobal("fetch",send.mockReset());
  send.mockResolvedValueOnce(ok(owned));
  ({api}=await openStudio(educator));
});
afterEach(() => {api.close(); vi.unstubAllGlobals()});

it("round-trips a draft edit using the format returned by the serving backend", async () => {
  const before = { ...saved, draft: flattenCourseDraft(saved.draft) };
  send.mockResolvedValueOnce(ok(before));
  const opened = await api.draft(saved.path_id);
  const edit = { ...opened.draft, title: "Updated course" };
  const after = { ...before, draft: flattenCourseDraft(edit), draft_revision: saved.draft_revision + 1 };
  send.mockResolvedValueOnce(ok(after));
  await expect(api.saveDraft(opened, edit)).resolves.toMatchObject({ draft: edit, legacyStructure: true });
  expect(JSON.parse(String(send.mock.calls.at(-1)?.[1]?.body))).toEqual({
    base_revision: saved.draft_revision, draft: after.draft,
  });
});

it("reads automatically completed practice attempts and accepts older activity responses", async () => {
  const attempt = { ...completed.attempt, outcome: "objectives_completed" };
  const { path_id, step_id } = attempt;
  const publication_id = publication.publication_id;
  const scope = { pathId: path_id, stepId: step_id, publicationId: publication_id };
  const stats = { path_id, step_id, publication_id, attempt_count: 1, in_progress: 0,
    ended_by_student: 0, interrupted: 0, failed_to_start: 0, objectives: [] };
  send.mockResolvedValueOnce(ok({ items: [attempt], next_cursor: null }))
    .mockResolvedValueOnce(ok({ ...completed, attempt }))
    .mockResolvedValueOnce(ok({ ...stats, objectives_completed: 1 }))
    .mockResolvedValueOnce(ok({ ...stats, ended_by_student: 1 }));

  await expect(api.attempts(scope)).resolves.toMatchObject({ items: [attempt] });
  await expect(api.detail(scope, attempt.id)).resolves.toMatchObject({ attempt, passed: true });
  await expect(api.stats(scope)).resolves.toMatchObject({ objectives_completed: 1, ended_by_student: 0 });
  await expect(api.stats(scope)).resolves.toMatchObject({ objectives_completed: 0, ended_by_student: 1 });
});

it("scopes student results to the selected publication, assignment and cursor", async () => {
  const { path_id, step_id } = completed.attempt;
  const publication_id = publication.publication_id;
  const scope = { pathId: path_id, publicationId: publication_id, stepId: step_id };
  const page = { path_id, publication_id, step_id,
    steps: [{ step_id, title: "Clarify the routine", mode: "practice" }],
    summary: { student_count: 1, active_student_count: 0, scored_attempt_count: 0, average_score_percent: null },
    items: [{ student_id: "a".repeat(64), display_name: "Fictional Learner", attempt_count: 0,
      passed_step_count: 0, latest_attempt: null }],
    next_cursor: null,
  };
  send.mockResolvedValueOnce(ok(page)).mockResolvedValueOnce(ok({ ...page, step_id: null }));
  await expect(api.studentResults(scope, "test-cursor")).resolves.toEqual(page);
  expect(send.mock.calls.at(-1)?.[0]).toBe(
    `/v2/studio/paths/${path_id}/results?publication_id=${publication_id}&step_id=${step_id}&cursor=test-cursor`,
  );
  await expect(api.studentResults(scope)).rejects.toMatchObject({status:502, code:"response_mismatch"});
});

describe("educator session", () => {
  it("makes an authenticated same-origin non-cacheable request before returning the workspace", () => {
    expect(send.mock.calls[0][0]).toBe("/v2/studio/paths");
    expect(send.mock.calls[0][1]).toMatchObject({ credentials:"same-origin", mode:"same-origin", cache:"no-store",
      redirect:"error", headers:{} });
    expect(new Headers(send.mock.calls[0][1]?.headers).has("Authorization")).toBe(false);
  });
  it("closes all reads on expiry and verifies a replacement account before returning a new client", async () => {
    const lost = vi.fn();
    send.mockResolvedValueOnce(ok(owned));
    const session = await openStudio(educator,{onAccessLost:lost});
    send.mockResolvedValueOnce(fail(401));
    await expect(session.api.assets()).rejects.toMatchObject({status:401});
    expect(lost).toHaveBeenCalledWith(401);
    await expect(session.api.workspace()).rejects.toMatchObject({status:401});
    send.mockResolvedValueOnce(ok({ ...owned, educator_id: otherEducator.subject }));
    const other = await openStudio(otherEducator);
    expect(other.workspace.educator_id).toBe(otherEducator.subject);
    other.api.close();
  });
  it("rejects a catalogue presented under a different account subject", async () => {
    send.mockResolvedValueOnce(ok(owned));
    await expect(openStudio(otherEducator)).rejects.toMatchObject({ status: 502, code: "response_mismatch" });
  });
  it("cannot send or return protected data after a different tab changes the session", async () => {
    let current = true;
    send.mockResolvedValueOnce(ok(owned));
    const { api: opened } = await openStudio(educator, { isCurrent: () => current });
    let finish!: (value: Response) => void;
    send.mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
    const pending = opened.draft(saved.path_id);
    current = false;
    finish(ok(saved));
    await expect(pending).rejects.toMatchObject({ name: "AbortError" });
    const requestCount = send.mock.calls.length;
    await expect(opened.characters()).rejects.toMatchObject({ name: "AbortError" });
    expect(send).toHaveBeenCalledTimes(requestCount);
    opened.close();
  });
  it("removes an authorized path when a rejected draft save confirms a lost path grant",async()=>{
    const lost=vi.fn();
    send.mockResolvedValueOnce(ok(owned));
    const {api:session}=await openStudio(educator,{onObjectLost:lost});
    send.mockResolvedValueOnce(fail(404)).mockResolvedValueOnce(fail(404));
    await expect(session.saveDraft(saved,saved.draft)).rejects.toMatchObject({status:404});
    expect(lost.mock.calls).toEqual([[{kind:"path",id:saved.path_id}]]);
    send.mockResolvedValueOnce(fail(404));
    await expect(session.draft(saved.path_id)).rejects.toMatchObject({status:404});
    expect(lost).toHaveBeenCalledTimes(1);
    session.close();
  });
  it("clears only the revoked character when a draft save loses an assignment grant",async()=>{
    const lost=vi.fn();
    send.mockResolvedValueOnce(ok(owned));
    const {api:session}=await openStudio(educator,{onObjectLost:lost});
    send.mockResolvedValueOnce(ok(characters));
    await session.characters();
    send.mockResolvedValueOnce(fail(404)).mockResolvedValueOnce(ok(saved)).mockResolvedValueOnce(ok(characters.slice(1)));
    await expect(session.saveDraft(saved,saved.draft)).rejects.toMatchObject({status:404});
    expect(lost.mock.calls).toEqual([[{kind:"character",id:characters[0].id}]]);
    send.mockRejectedValueOnce(new TypeError("lost")).mockResolvedValueOnce(fail(404));
    await expect(session.saveCharacter(newCharacter,true)).rejects.toMatchObject({status:0});
    expect(lost).toHaveBeenCalledTimes(1);
    session.close();
  });
  it("discards an older successful draft read arriving after revocation",async()=>{
    send.mockResolvedValueOnce(ok(owned));
    const {api:session}=await openStudio(educator);
    let finish!: (value:Response)=>void;
    send.mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve})).mockResolvedValueOnce(fail(404));
    const earlier=session.draft(saved.path_id);
    await expect(session.draft(saved.path_id)).rejects.toMatchObject({status:404});
    finish(ok(saved));
    await expect(earlier).rejects.toMatchObject({name:"AbortError"});
    session.close();
  });
  it("revokes the parent after a denied assignment review and discards a late response",async()=>{
    const lost=vi.fn();
    send.mockResolvedValueOnce(ok(owned));
    const {api:session}=await openStudio(educator,{onObjectLost:lost});
    let finish!: (response:Response)=>void;
    send.mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve}))
      .mockResolvedValueOnce(fail(404)).mockResolvedValueOnce(fail(404));
    const { step_id: stepId } = assignment.brief;
    const late=session.assignment(saved.path_id,stepId,assignment.draft_revision);
    await expect(session.assignment(saved.path_id,stepId,assignment.draft_revision)).rejects.toMatchObject({status:404});
    finish(ok(assignment));
    await expect(late).rejects.toMatchObject({name:"AbortError"});
    expect(lost.mock.calls).toEqual([[{kind:"path",id:saved.path_id}]]);
    session.close();
  });
  it("checks a missing historical attempt against its parent once without removing authorized data",async()=>{
    const lost=vi.fn();
    send.mockResolvedValueOnce(ok(owned));
    const {api:session}=await openStudio(educator,{onObjectLost:lost});
    let finish!: (response:Response)=>void;
    const parentRead = new Promise<void>(started => {
      send.mockResolvedValueOnce(fail(404)).mockResolvedValueOnce(fail(404))
        .mockImplementationOnce(() => new Promise(resolve => { finish = resolve; started(); }));
    });
    const scope={pathId:saved.path_id,publicationId:publication.publication_id,stepId:completed.attempt.step_id};
    const reads=Promise.allSettled([session.detail(scope,completed.attempt.id),session.attempts(scope)]);
    await parentRead;
    finish(ok(saved));
    expect((await reads).map(r=>r.status==="rejected" && r.reason.status)).toEqual([404,404]);
    expect(send.mock.calls.filter(([path])=>String(path).endsWith("/draft"))).toHaveLength(1);
    expect(lost).not.toHaveBeenCalled();
    session.close();
  });
  it("clears a missing character grant on a denied assembled assignment even when the path is accessible",async()=>{
    const lost=vi.fn();
    send.mockResolvedValueOnce(ok(owned));
    const {api:session}=await openStudio(educator,{onObjectLost:lost});
    send.mockResolvedValueOnce(ok(characters));
    await session.characters();
    send.mockResolvedValueOnce(fail(404)).mockResolvedValueOnce(ok(saved)).mockResolvedValueOnce(ok(characters.slice(1)));
    await expect(session.assignment(saved.path_id,completed.attempt.step_id,1)).rejects.toMatchObject({status:404});
    expect(lost.mock.calls).toEqual([[{kind:"character",id:characters[0].id}]]);
    session.close();
  });
  it("rejects mismatched selections and malformed exam projections",async () => {
    send.mockResolvedValueOnce(ok(incomplete));
    await expect(api.draft(saved.path_id)).rejects.toMatchObject({status:502});
    const brief = {...examBrief, publication_id:null, criteria:["private"]};
    send.mockResolvedValueOnce(ok({...assignment, brief}));
    await expect(api.assignment(saved.path_id,brief.step_id,assignment.draft_revision)).rejects.toMatchObject({status:502});
  });
  it("discards a late response even when the fetch implementation ignores cancellation",async () => {
    const controller = new AbortController();
    let finish!: (r:Response) => void;
    send.mockImplementationOnce(() => new Promise(resolve => {finish=resolve}));
    const request = api.draft(saved.path_id,controller.signal);
    controller.abort();
    finish(ok(saved));
    await expect(request).rejects.toMatchObject({name:"AbortError"});
  });
  it("never exposes server diagnostics and enforces Retry-After on the resource",async () => {
    const calls = send.mock.calls.length;
    send.mockResolvedValueOnce(fail(429,{"Retry-After":"10"}));
    await expect(api.characters()).rejects.toMatchObject({status:429,retryAt:expect.any(Number)});
    await expect(api.characters()).rejects.toMatchObject({code:"rate_limited"});
    expect(send.mock.calls.length).toBe(calls+1);
    send.mockResolvedValueOnce(fail(503));
    await expect(api.draft(saved.path_id)).rejects.toMatchObject({status:503,message:"The service is unavailable. Try again shortly."});
  });
});

describe("account authentication and enrolment", () => {
  it("uses same-origin cookies and protects every auth write while allowing retry after invalid credentials", async () => {
    const auth = createStudioAuthentication();
    send.mockResolvedValueOnce(ok(accounts.bad_login, 401))
      .mockResolvedValueOnce(ok(accounts.new_educator, 201))
      .mockResolvedValueOnce(ok(accounts.new_educator))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(auth.login(accounts.login_learner)).rejects.toMatchObject({
      status: 401, code: "invalid_credentials", message: "Check your email and password.",
    });
    await expect(auth.register(accounts.register_educator)).resolves.toEqual(educator);
    await expect(auth.session()).resolves.toEqual(educator);
    await expect(auth.logout()).resolves.toBeUndefined();
    const requests = send.mock.calls.slice(1);
    expect(requests.map(([path]) => path)).toEqual(["login", "register", "session", "logout"].map(action => `/v2/auth/studio/${action}`));
    expect(requests.map(([, options]) => options?.credentials)).toEqual(Array(4).fill("same-origin"));
    expect(requests.map(([, options]) => options?.referrerPolicy)).toEqual(["strict-origin", "strict-origin", "no-referrer", "strict-origin"]);
    expect(requests.map(([, options]) => new Headers(options?.headers).get("X-Avelius-Studio"))).toEqual(["1", "1", null, "1"]);
    expect(requests[3][1]?.body).toBeUndefined();
    auth.close();
  });
  it("distinguishes a rejected browser origin from missing educator access", async () => {
    const auth = createStudioAuthentication();
    const rejectedOrigin = () => ok({ error: { code: "csrf_rejected", fields: [] } }, 403);
    send.mockResolvedValueOnce(rejectedOrigin());
    await expect(auth.login(accounts.login_learner)).rejects.toMatchObject({
      status: 403, code: "csrf_rejected", message: expect.stringContaining("Open Case Studio directly"),
    });
    auth.close();

    const lost = vi.fn();
    send.mockResolvedValueOnce(ok(owned));
    const { api: session } = await openStudio(educator, { onAccessLost: lost });
    send.mockResolvedValueOnce(rejectedOrigin()).mockResolvedValueOnce(ok(owned));
    await expect(session.saveDraft(saved, saved.draft)).rejects.toMatchObject({ code: "csrf_rejected" });
    expect(lost).not.toHaveBeenCalled();
    await expect(session.workspace()).resolves.toEqual(owned);
    session.close();
  });
  it("uses scoped invite paths and keeps caller-owned retry keys stable for writes", async () => {
    const key = accounts.refresh_learner.operation_id;
    const pathId = accounts.invite.path_id;
    const created = { ...saved, path_id: pathId, draft_revision: 1, draft: accounts.draft, current_publication_id: null };
    send.mockRejectedValueOnce(new TypeError("lost create acknowledgement")).mockResolvedValueOnce(ok(created, 201))
      .mockResolvedValueOnce(ok({ ...accounts.invite, code: null }))
      .mockResolvedValueOnce(ok(accounts.invite))
      .mockResolvedValueOnce(ok({ ...accounts.invite, path_id: saved.path_id }));
    await expect(api.createCourse(accounts.create_course, key)).rejects.toMatchObject({ status: 0 });
    await expect(api.createCourse(accounts.create_course, key)).resolves.toEqual(created);
    await expect(api.invite(pathId)).resolves.toMatchObject({ path_id: pathId, code: null });
    await expect(api.writeInvite(pathId, "create", key)).resolves.toEqual(accounts.invite);
    await expect(api.writeInvite(pathId, "replace", key)).rejects.toMatchObject({ status: 502, code: "response_mismatch" });
    const writes = send.mock.calls.slice(1).filter(([, options]) => options?.method === "POST");
    expect(writes.map(([path]) => path)).toEqual(["/v2/studio/paths", "/v2/studio/paths",
      `/v2/studio/paths/${pathId}/invite`, `/v2/studio/paths/${pathId}/invite`]);
    expect(writes.map(([, options]) => new Headers(options?.headers).get("Idempotency-Key"))).toEqual(Array(4).fill(key));
    expect(writes.map(([, options]) => JSON.parse(String(options?.body)))).toEqual([
      accounts.create_course, accounts.create_course, accounts.create_invite, accounts.replace_invite,
    ]);
  });
});

describe("team credential compatibility", () => {
  it("omits cookies and retries creation against the same granted ID and base revision", async () => {
    const pathId = accounts.invite.path_id;
    const catalogue = { ...workspace, available_path_ids: [pathId] };
    const key = accounts.refresh_learner.operation_id;
    send.mockResolvedValueOnce(ok(catalogue)).mockResolvedValueOnce(ok(catalogue))
      .mockRejectedValueOnce(new TypeError("lost draft request")).mockResolvedValueOnce(fail(404));
    const { api: legacy } = await openLegacyStudio("scoped-team-fixture");
    await expect(legacy.createCourse(accounts.create_course, key)).rejects.toMatchObject({ status: 0 });
    const firstWrite = JSON.parse(String(send.mock.calls[3][1]?.body));
    const saved = { path_id: pathId, draft_revision: 1, draft: firstWrite.draft, current_publication_id: null, checks: [] };
    send.mockResolvedValueOnce(ok(saved));
    await expect(legacy.createCourse(accounts.create_course, key)).resolves.toEqual(saved);
    const last = send.mock.calls.at(-1)!;
    expect(last[0]).toBe(`/v2/studio/paths/${pathId}/draft`);
    expect(last[1]).toMatchObject({ credentials: "omit", method: "PUT", headers: { Authorization: "Bearer scoped-team-fixture" } });
    expect(new Headers(last[1]?.headers).has("X-Avelius-Studio")).toBe(false);
    expect(JSON.parse(String(last[1]?.body))).toEqual(firstWrite);
    expect(firstWrite.base_revision).toBe(0);
    expect(firstWrite.draft.steps).toMatchObject([{ mode: "exam", lesson_id: firstWrite.draft.lessons[0].id }]);
    legacy.close();
  });
});

describe("saved revisions",() => {
  it("reconciles a lost save acknowledgement including the incremented case revision",async () => {
    const pending = structuredClone(saved.draft);
    pending.cases[0].public_situation = "A changed fictional setting.";
    const changed = structuredClone(pending);
    changed.cases[0].revision++;
    const head = {...saved,draft_revision:saved.draft_revision+1,draft:changed};
    send.mockRejectedValueOnce(new TypeError("connection closed")).mockResolvedValueOnce(ok(head));
    expect(await api.saveDraft(saved,pending)).toEqual(head);
    expect(send.mock.calls.slice(1).map(([,opts])=>opts?.method)).toEqual(["PUT","GET"]);
    expect(pending.cases[0].revision).toBe(saved.draft.cases[0].revision);
  });
  it("preserves a simultaneous writer’s unrelated edits and reports overlapping fields before reapply",async () => {
    const pending = structuredClone(saved.draft);
    pending.steps[0].title = "Pending title";
    const current:DraftView = structuredClone(saved);
    current.draft_revision++;
    current.draft.steps[0].title = "A concurrent title";
    current.draft.steps[0].task = "A concurrent task";
    send.mockResolvedValueOnce(ok(stale,409)).mockResolvedValueOnce(ok(current));
    await expect(api.saveDraft(saved,pending)).rejects.toMatchObject({status:409,currentRevision:current.draft_revision});
    const proposed = rebaseDraft(saved,pending,current);
    expect(proposed.draft.steps[0]).toMatchObject({title:"Pending title",task:"A concurrent task"});
    expect(proposed.conflicts).toContain("/draft/steps/" + pending.steps[0].id + "/title");
    expect(current.draft.steps[0].title).toBe("A concurrent title");
  });
  it("retains a stable create ID when the service commits but the response is lost",async () => {
    const rows = new Map<string,Character>();
    send.mockImplementation(async (path,opts) => {
      if (opts?.method==="POST") {
        const record = JSON.parse(String(opts.body)) as Character;
        rows.set(record.id,record);
        throw new TypeError("lost");
      }
      return ok(rows.get(String(path).split("/").at(-1)!));
    });
    expect(await api.saveCharacter(newCharacter,true)).toEqual(newCharacter);
    expect(rows.size).toBe(1);
    expect(send.mock.calls.filter(([,o])=>o?.method==="POST")).toHaveLength(1);
  });
  it("keeps 422 field pointers available and avoids a second unconfirmed write",async () => {
    const fields = [{path:"/name",code:"invalid",message:"Provide a name."}];
    send.mockResolvedValueOnce(ok({error:{fields,code:"invalid_fields"}},422));
    await expect(api.saveCharacter(characters[0],false)).rejects.toMatchObject({status:422,fields});
    expect(send).toHaveBeenCalledTimes(2);
  });
  it("resolves a lost publication by the exact submitted draft revision",async () => {
    send.mockRejectedValueOnce(new TypeError("lost")).mockResolvedValueOnce(ok({items:[publication],next_cursor:null}));
    expect(await api.publish(saved.path_id,publication.draft_revision)).toEqual(publication);
    expect(send.mock.calls.at(-1)?.[0]).toContain("?draft_revision="+publication.draft_revision);
  });
  it("rejects a returned attempt when the pinned assignment belongs to a different scope",async () => {
    const scope = {pathId:saved.path_id, stepId:completed.attempt.step_id, publicationId:publication.publication_id};
    send.mockResolvedValueOnce(ok({...completed,pin:{...completed.pin,step_id:saved.draft.steps[1].id}}));
    await expect(api.detail(scope,completed.attempt.id)).rejects.toMatchObject({status:502});
  });
});
