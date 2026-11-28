import {createPrivateKey, randomUUID, sign} from "node:crypto";
import type {Page} from "@playwright/test";
import {z} from "zod";
import {
  attemptSchema, briefSchema, detailSchema, draftViewSchema, publicPathSchema, reviewSchema, transcriptSchema,
  type PublicPath,
} from "../../src/lib/contracts";
import {characters, saved} from "../fixtures/studio";

export function check(condition:unknown, code:string):asserts condition {
  if (!condition) throw new Error(code);
}
export function publicOnly(payload:unknown) {
  check(!/ACTOR_PRIVATE|EXAM_PRIVATE|clinician_truth|reviewer_policy_version/.test(JSON.stringify(payload)), "public_projection");
}
function token(role:"educator"|"learner", pathId:string) {
  // The explicitly disposable issuer in backend/tools/demo_token.py uses these 32 bytes.
  const key=createPrivateKey({format:"der",type:"pkcs8",key:Buffer.concat([
    Buffer.from("302e020100300506032b657004220420","hex"),Buffer.from(Array.from({length:32},(_,i)=>i)),
  ])});
  const encode=(s:unknown)=>Buffer.from(JSON.stringify(s)).toString("base64url");
  const now=Math.floor(Date.now()/1000);
  const text=encode({alg:"EdDSA",typ:"JWT"})+"."+encode({
    sub:"studio-fixture-"+role+"-"+randomUUID(),role,case_ids:[saved.draft.cases[0].id],
    path_ids:[pathId],character_ids:characters.map(c=>c.id),iss:"avelius-team",aud:"avelius-api",iat:now,exp:now+1800,
  });
  return text+"."+sign(null,Buffer.from(text),key).toString("base64url");
}
export async function provision(page:Page) {
  const pathId=randomUUID();
  const educator=token("educator",pathId);
  const learner=token("learner",pathId);
  const path="/v2/studio/paths/"+pathId;
  await page.goto("/");
  const opened=draftViewSchema.parse(await request(page,educator,path+"/draft","PUT",{base_revision:0,draft:saved.draft}));
  check(opened.path_id===pathId && !opened.checks.length && opened.current_publication_id===null,"seed");
  return {pathId,educator,learner,path,opened};
}
interface Reply {status:number;body:unknown}
async function send(page:Page,bearer:string,url:string,method:string,body?:unknown,key?:string):Promise<Reply> {
  return page.evaluate(async ({bearer,url,method,body,key})=>{
    const response=await fetch(url,{method,mode:"same-origin",redirect:"error",cache:"no-store",credentials:"omit",
      headers:{Authorization:"Bearer "+bearer,...(body===undefined?{}:{"Content-Type":"application/json"}),...(key?{"Idempotency-Key":key}:{})},
      body:body===undefined?undefined:JSON.stringify(body)});
    return {status:response.status,body:await response.json().catch(()=>null)};
  },{bearer,url,method,body,key});
}
export async function request(page:Page,token:string,url:string,method="GET",body?:unknown,key?:string) {
  const r=await send(page,token,url,method,body,key);
  check(r.status>=200 && r.status<300,"http_"+r.status);
  return r.body;
}
export async function denied(page:Page,token:string,url:string) {
  const r=await send(page,token,url,"GET");
  check([403,404].includes(r.status),"scope_denial");
}
export async function learn(page:Page,learner:string,pathId:string) {
  const body=await request(page,learner,"/v2/paths/"+pathId);
  publicOnly(body);
  const path=publicPathSchema.parse(body);
  check(path.path_id===pathId && path.publication_id,"published_path");
  return path;
}
export async function start(page:Page,learner:string,path:PublicPath,stepId:string) {
  const body=await request(page,learner,"/v2/paths/"+path.path_id+"/steps/"+stepId+"/brief?publication_id="+path.publication_id);
  publicOnly(body);
  const brief=briefSchema.parse(body);
  const key=randomUUID();
  const payload={path_id:path.path_id,step_id:stepId,expected_publication_id:path.publication_id};
  const once=()=>request(page,learner,"/v2/attempts","POST",payload,key);
  const attempt=attemptSchema.parse(await once());
  check(brief.step_id===stepId && brief.publication_id===path.publication_id &&
    attempt.patient_name===brief.patient_name && attempt.publication_id===brief.publication_id && attempt.id===attemptSchema.parse(await once()).id,"start_pin");
  return {attempt,brief};
}
export async function openCall(page:Page,learner:string,attemptId:string) {
  const join=z.object({media_path:z.string(),ticket:z.string(),transport:z.literal("avelius.media.v2")})
    .parse(await request(page,learner,"/v2/attempts/"+attemptId+"/join","POST"));
  check(join.media_path==="/v2/attempts/"+attemptId+"/media","media_path");
  // Keep the live WSS channel open while Playwright returns to the educator window.
  const handle=await page.evaluateHandle(async ({media_path,ticket,transport})=>{
    const ws=new WebSocket("wss://"+location.host+media_path,transport);
    let frames=0, seq=0, fault=false;
    const allowed:Record<string,string[]>={ready:["type","epoch"],audio:["type","turn_id","offset_samples","pcm"],
      audio_end:["type","turn_id","samples"],caption:["type","turn_id","speaker","text"],
      stop:["type","turn_id"],state:["type","state"],pong:["type"]};
    ws.onopen=()=>ws.send(JSON.stringify({type:"admit",ticket}));
    ws.onmessage=event=>{
      const frame=JSON.parse(String(event.data));
      if (!allowed[frame.type] || Object.keys(frame).sort().join()!==[...allowed[frame.type]].sort().join() ||
        /ACTOR_PRIVATE|EXAM_PRIVATE/.test(String(event.data))) {fault=true;ws.close();return;}
      if (frame.type==="ready") ws.send(JSON.stringify({type:"ping"}));
      if (frame.type==="audio_end") {
        ws.send(JSON.stringify({type:"played",turn_id:frame.turn_id,samples:frame.samples}));
        ws.send(JSON.stringify({type:"ping"}));
      }
      if (frame.type==="pong") frames++;
    };
    async function received(count:number) {
      const end=performance.now()+10000;
      while (!fault && ws.readyState!==WebSocket.CLOSED && performance.now()<end && frames<count) {
        await new Promise(resolve=>setTimeout(resolve,15));
      }
      if (fault || frames<count) throw new Error("fixture_media_receipt");
    }
    await received(1);
    async function admissionSpent(): Promise<boolean> {
      const duplicate=new WebSocket("wss://"+location.host+media_path,transport);
      return new Promise(resolve=>{
        let receivedData=false;
        const timer=setTimeout(()=>{duplicate.close();resolve(false)},6000);
        duplicate.onopen=()=>duplicate.send(JSON.stringify({type:"admit",ticket}));
        duplicate.onmessage=()=>{receivedData=true;duplicate.close()};
        duplicate.onclose=event=>{
          clearTimeout(timer);
          resolve(!receivedData && event.code===1008 && ws.readyState===WebSocket.OPEN);
        };
      });
    }
    return {admissionSpent, async turn() {
      const expected=frames+1;
      ws.send(JSON.stringify({type:"audio",seq:seq++,pcm:"AAA="}));
      await received(expected);
    },close(){ws.close();},privateFree(){return !fault;}};
  },join);
  return handle;
}
export async function end(page:Page,learner:string,attemptId:string) {
  const done=()=>request(page,learner,"/v2/attempts/"+attemptId+"/end","POST",{reason:"ended_by_student"});
  const first=attemptSchema.parse(await done()),second=attemptSchema.parse(await done());
  check(first.id===attemptId && first.phase==="ended" && second.id===first.id && first.ended_at===second.ended_at,"duplicate_end");
}
export const learnerDetailSchema=detailSchema.omit({pin:true});
export async function review(page:Page,learner:string,attemptId:string) {
  const url="/v2/attempts/"+attemptId;
  const deadline=Date.now()+45000;
  while (Date.now()<deadline) {
    const detail=learnerDetailSchema.parse(await request(page,learner,url));
    if (detail.review && detail.attempt.review_status==="available" && detail.attempt.closure==="confirmed") {
      const review=reviewSchema.parse(detail.review);
      const transcript=transcriptSchema.parse(await request(page,learner,url+"/transcript?revision="+review.transcript_revision));
      check(transcript.attempt_id===attemptId && transcript.revision===review.transcript_revision &&
        transcript.revision===detail.attempt.transcript_revision,"assessed_revision");
      return {detail,review,transcript};
    }
    check(detail.attempt.review_status!=="failed","worker_failed");
    await new Promise(resolve=>setTimeout(resolve,150));
  }
  throw new Error("worker_deadline");
}
