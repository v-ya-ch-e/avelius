"use client";
import {useEffect, useEffectEvent, useRef, useState} from "react";
import {Button} from "@/components/ui/button";
import {Badge} from "@/components/ui/badge";
import {StudioError, type EvidenceScope, type StudioApi} from "@/lib/api";
import type {Attempt, Detail, Transcript} from "@/lib/contracts";

export const words = (value:string) => value.replaceAll("_"," ");
export function callOutcome({outcome, phase}:Pick<Attempt,"outcome"|"phase">) {
  return outcome === "objectives_completed" ? "Ended after objectives were met" : words(outcome ?? phase);
}
export type EvidenceApi = Pick<StudioApi,"publications"|"stats"|"attempts"|"detail"|"transcript"|"retryReview">;
type Turn = Transcript["turns"][number];
type Citation = {turn_id:string;quote:string};

function delivered(turn:Turn) {
  if (turn.speaker === "patient" && turn.delivery !== "played" && turn.delivery !== "partial") return "";
  if (turn.speaker === "student" && turn.delivery !== "captured") return "";
  return Array.from(turn.text).slice(0,turn.verified_prefix_chars).join("");
}
function cite(turns:Turn[], ref:Citation) {
  const turn = turns.find(t=>t.id === ref.turn_id);
  return !!turn && turn.finality === "final" && !!ref.quote && delivered(turn).includes(ref.quote);
}
function clock(ms:number) {
  const seconds = Math.floor(ms/1000);
  return Math.floor(seconds/60) + ":" + String(seconds%60).padStart(2,"0");
}
interface Snapshot {detail?:Detail; transcript?:Transcript; error?:StudioError}
export function AttemptEvidence({api, scope, attemptId, publicationNumber, onChange}:{
  api:EvidenceApi; scope:EvidenceScope; attemptId:string; publicationNumber:number; onChange:()=>void;
}) {
  const [snapshot,setSnapshot] = useState<Snapshot>({});
  const [request, setRequest] = useState(0);
  const [selection, setSelection] = useState<{revision:number;ref:Citation}|null>(null);
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState<StudioError|null>(null);
  const retryController = useRef<AbortController|null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const known = useRef<{detail:Detail;transcript?:Transcript}|null>(null);
  const notifyChange = useEffectEvent(onChange);
  const {pathId,stepId,publicationId} = scope;
  useEffect(() => () => retryController.current?.abort(), []);
  useEffect(() => {
    if (window.location.hash === "#attempt-heading") heading.current?.focus();
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    let timer:ReturnType<typeof setTimeout>;
    let loading = false;
    const {signal} = controller;
    const read = async () => {
      if (loading || signal.aborted) return;
      clearTimeout(timer);
      loading = true;
      let current:Detail|undefined;
      let delay = 5000;
      try {
        current = await api.detail({pathId,stepId,publicationId},attemptId,signal);
        if (signal.aborted) return;
        const previous = known.current;
        const changed = previous && (previous.detail.attempt.transcript_revision !== current.attempt.transcript_revision ||
          previous.detail.attempt.review_status !== current.attempt.review_status ||
          previous.detail.attempt.outcome !== current.attempt.outcome);
        if (changed) notifyChange();
        let transcript = previous?.transcript;
        if (!transcript || transcript.revision !== current.attempt.transcript_revision) {
          known.current = {detail:current};
          setSelection(null);
          setSnapshot({detail:current});
          transcript = await api.transcript(attemptId,current.attempt.transcript_revision,signal);
        }
        if (signal.aborted) return;
        known.current = {detail:current,transcript};
        setSnapshot({detail:current,transcript});
      } catch (e) {
        if (signal.aborted) return;
        const error = e instanceof StudioError ? e : new StudioError(503);
        const denied = [401,403,404].includes(error.status);
        if (denied && known.current) notifyChange();
        known.current = null;
        setSelection(null);
        setSnapshot({detail:denied ? undefined : current,error});
        if (denied) return;
        delay = Math.max(delay,(error.retryAt ?? 0)-Date.now());
      } finally {
        loading = false;
      }
      if (!signal.aborted && !document.hidden) timer = setTimeout(read,delay);
    };
    const visible = () => { if (!document.hidden) void read(); };
    void read();
    window.addEventListener("focus",visible);
    document.addEventListener("visibilitychange",visible);
    return () => {
      controller.abort();
      clearTimeout(timer);
      window.removeEventListener("focus",visible);
      document.removeEventListener("visibilitychange",visible);
    };
  },[api,attemptId,pathId,stepId,publicationId,request]);

  const refresh = () => { setRetryError(null); setRequest(n=>n+1); };
  async function retryAssessment() {
    if (retryController.current) return;
    const controller = new AbortController();
    retryController.current = controller;
    setRetryError(null);
    setRetrying(true);
    try {
      await api.retryReview(scope,attemptId,controller.signal);
      if (!controller.signal.aborted) refresh();
    } catch (e) {
      if (!controller.signal.aborted) {
        const error=e instanceof StudioError ? e : new StudioError(503);
        if ([401,403,404].includes(error.status)) {
          known.current=null;
          setSnapshot({error});
          setSelection(null);
          setRequest(value=>value+1);
        }
        setRetryError(error);
      }
    } finally {
      retryController.current = null;
      if (!controller.signal.aborted) setRetrying(false);
    }
  }
  const {detail,transcript,error} = snapshot;
  const attempt = detail?.attempt;
  const pin = detail?.pin;
  const review = detail?.review;
  const turns = transcript?.turns ?? [];
  const supported = !!(review && transcript && attempt?.review_status === "available" &&
    review.transcript_revision === transcript.revision &&
    review.summary_evidence.every(e=>cite(turns,e)) &&
    review.moments.every(m=>cite(turns,m.excerpt) && m.turn_ids.every(id=>turns.some(t=>t.id===id))) &&
    review.objectives.every(o=>o.evidence.every(e=>cite(turns,e)) &&
      (!["partly_demonstrated","demonstrated"].includes(o.status) || o.evidence.length>0)));
  const selected = selection && selection.revision===transcript?.revision ? selection.ref : null;
  function evidenceLink(ref:Citation, index:number) {
    return <a key={index} className="block w-fit rounded-sm text-sm leading-relaxed text-mint underline decoration-dotted underline-offset-4"
      href={"#turn-"+ref.turn_id} onClick={event=>{
        event.preventDefault();
        setSelection({revision:transcript!.revision,ref});
        document.getElementById("turn-"+ref.turn_id)?.focus();
      }}>“{ref.quote}”</a>;
  }
  return <section aria-labelledby="attempt-heading" className="mt-6 space-y-5 rounded-xl border bg-secondary p-3 min-[711px]:p-5 max-[711px]:wrap-anywhere">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 ref={heading} tabIndex={-1} className="text-xl font-medium" id="attempt-heading">Attempt details</h2>
      <Button type="button" variant="outline" onClick={refresh}>Refresh evidence</Button>
    </div>
    {error && <p role="alert">{error.message}</p>}
    {!detail && !error && <p role="status">Loading the recorded attempt…</p>}
    {attempt && pin && <>
      <div><h3 className="text-lg font-medium">{attempt.patient_name}</h3>
        <p className="text-sm text-muted-foreground capitalize">{attempt.mode} · {clock(attempt.duration_ms)}</p></div>
      <dl className="grid gap-x-5 gap-y-3 sm:grid-cols-2 xl:grid-cols-3">
        {Object.entries({
          "Call outcome":callOutcome(attempt),
          "Transcript completeness":attempt.transcript_status, "Review status":words(attempt.review_status),
          "Attempt ID":attempt.id, "Publication ID":pin.publication_id, "Step ID":pin.step_id,
          "Case ID":pin.case_id,"Case revision":pin.case_revision,"Character ID":pin.character_id,
          "Character revision":pin.character_revision,"Published rubric":"Version "+publicationNumber+" · step "+pin.step_id,
          "Reviewer policy":pin.reviewer_policy_version,"Transcript revision":attempt.transcript_revision,
        }).map(([term,value])=><div key={term}><dt className="text-sm text-muted-foreground">{term}</dt>
          <dd className="break-all">{value}</dd></div>)}
      </dl>
      <section aria-label="Assessment" className="space-y-3 border-t pt-4">
        <h3 className="text-lg font-medium">Assessment</h3>
        {review && transcript && !supported && <p role="status">The feedback could not be verified against this transcript revision.</p>}
        {supported && review && <>
          <p>{review.summary}</p>
          {!review.assessable_count ? <p>Insufficient evidence for an overall rating.</p> :
            <div className="flex flex-wrap gap-2">
              <Badge variant="secondary">{review.objectives.reduce((points,o)=>points+(o.status==="demonstrated"?1:o.status==="partly_demonstrated"?0.5:0),0)} of {review.assessable_count} points</Badge>
              <Badge variant="secondary">{review.demonstrated_count} fully demonstrated</Badge>
              {review.score_percent !== null && <Badge variant="secondary">{review.score_percent}%{review.rating && " · "+review.rating}</Badge>}
            </div>}
          <ul className="space-y-3">{review.objectives.map(o=><li className="rounded-lg bg-card p-3" key={o.objective_id}>
            <h4 className="font-medium">{o.label}</h4>
            <p className="text-sm capitalize text-mint">{words(o.status)}</p>
            <p>{o.explanation}</p>{o.limitation && <p className="text-sm text-muted-foreground">{o.limitation}</p>}
            {o.evidence.map(evidenceLink)}
          </li>)}</ul>
          {review.moments.length>0 && <section><h4 className="font-medium">Recorded moments</h4>
            {review.moments.map(m=><div key={m.id} className="mt-2"><h5>{clock(m.at_ms)} · {m.title}</h5>
              <p>{m.explanation}</p>{evidenceLink(m.excerpt,0)}</div>)}</section>}
          {review.next_step && <p><strong>Next step</strong> · {review.next_step}</p>}
        </>}
        {!review && <p role="status">{attempt.review_status==="unavailable" ? "Insufficient evidence for feedback." :
          attempt.review_status==="preparing" ? "Feedback is being prepared for this revision." :
          attempt.review_status==="failed" ? "Assessment processing failed." : "Feedback is not yet available."}</p>}
        {attempt.review_status==="failed" && attempt.phase==="ended" && ["partial","complete"].includes(attempt.transcript_status) &&
          <Button variant="outline" disabled={retrying} onClick={retryAssessment}>{retrying?"Retrying assessment…":"Retry assessment"}</Button>}
        {retryError && <p role="alert">{retryError.status===404 ? "Assessment retry is unavailable for this attempt." : retryError.message}</p>}
      </section>
      <section aria-labelledby="timeline-heading" className="space-y-3 border-t pt-4">
        <h3 className="text-lg font-medium" id="timeline-heading">Call timeline</h3>
        {!transcript && !error && <p role="status">Loading transcript revision {attempt.transcript_revision}…</p>}
        {transcript && !turns.length && <p>No dialogue is available for this revision.</p>}
        <ol className="space-y-2">{turns.map(t=>{
          const content = delivered(t);
          const quote = selected?.turn_id===t.id ? selected.quote : null;
          const index = quote ? content.indexOf(quote) : -1;
          return <li key={t.id} id={"turn-"+t.id} tabIndex={-1} className="break-words rounded-lg bg-card p-3">
            <p className="text-sm text-muted-foreground">{clock(t.start_ms)} · {t.speaker==="student"?"Learner":"Patient"}
              {t.interrupted && " · Interrupted"}{t.finality==="provisional" && " · Provisional"}</p>
            <p>{quote && index>=0 ? <>{content.slice(0,index)}<mark className="rounded-sm bg-mint px-0.5 text-background">{quote}</mark>{content.slice(index+quote.length)}</> :
              content || "Delivered wording unavailable."}</p>
          </li>})}</ol>
      </section>
    </>}
  </section>;
}
