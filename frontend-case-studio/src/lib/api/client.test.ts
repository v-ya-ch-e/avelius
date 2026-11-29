import {afterEach, beforeEach, describe, expect, it, vi} from "vitest";
import {assignment, characters, completed, examBrief, incomplete, newCharacter, publication, saved, stale, workspace} from "../../../tests/fixtures/studio";
import {openStudio, rebaseDraft} from ".";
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
const send = vi.fn<typeof fetch>();
let api:StudioApi;
beforeEach(async () => {
  vi.stubGlobal("window", {location: new URL("https://studio.example.invalid")});
  vi.stubGlobal("fetch",send.mockReset());
  send.mockResolvedValueOnce(ok(workspace));
  ({api}=await openStudio("short-lived-example"));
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

describe("educator session", () => {
  it("makes an authenticated same-origin non-cacheable request before returning the workspace", () => {
    expect(send.mock.calls[0][0]).toBe("/v2/studio/paths");
    expect(send.mock.calls[0][1]).toMatchObject({credentials:"omit", mode:"same-origin", cache:"no-store",
      redirect:"error",headers:{Authorization:"Bearer short-lived-example"}});
  });
  it("closes all reads on expiry and verifies a replacement credential before returning a new client", async () => {
    const lost = vi.fn();
    send.mockResolvedValueOnce(ok(workspace));
    const session = await openStudio("example-2",{onAccessLost:lost});
    send.mockResolvedValueOnce(fail(401));
    await expect(session.api.assets()).rejects.toMatchObject({status:401});
    expect(lost).toHaveBeenCalledWith(401);
    await expect(session.api.workspace()).rejects.toMatchObject({status:401});
    send.mockResolvedValueOnce(ok({...workspace,educator_id:"another-educator"}));
    const other = await openStudio("fresh-example");
    expect(other.workspace.educator_id).toBe("another-educator");
    other.api.close();
  });
  it("removes an authorized path when a rejected draft save confirms a lost path grant",async()=>{
    const lost=vi.fn();
    send.mockResolvedValueOnce(ok(workspace));
    const {api:session}=await openStudio("scope-example",{onObjectLost:lost});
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
    send.mockResolvedValueOnce(ok(workspace));
    const {api:session}=await openStudio("scope-example",{onObjectLost:lost});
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
    send.mockResolvedValueOnce(ok(workspace));
    const {api:session}=await openStudio("scope-example");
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
    send.mockResolvedValueOnce(ok(workspace));
    const {api:session}=await openStudio("scope-example",{onObjectLost:lost});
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
    send.mockResolvedValueOnce(ok(workspace));
    const {api:session}=await openStudio("scope-example",{onObjectLost:lost});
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
    send.mockResolvedValueOnce(ok(workspace));
    const {api:session}=await openStudio("scope-example",{onObjectLost:lost});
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
