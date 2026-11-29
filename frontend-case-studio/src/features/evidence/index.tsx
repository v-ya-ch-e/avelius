"use client";
import {useState, type ReactNode} from "react";
import {Button} from "@/components/ui/button";
import {Label} from "@/components/ui/label";
import {SelectField} from "@/components/ui/select-field";
import {useStudioRead, type StudioError, type EvidenceScope} from "@/lib/api";
import type {Publication} from "@/lib/contracts";
import {AttemptEvidence, callOutcome, type EvidenceApi, words} from "./attempt";

const coverageColumns = {
  demonstrated: "Demonstrated",
  assessable: "Assessable",
  cannot_assess: "Cannot assess",
  awaiting_or_failed_review: "Awaiting or failed review",
} as const;
const coverageKeys = Object.keys(coverageColumns) as (keyof typeof coverageColumns)[];

export interface EvidenceProps {
  api:EvidenceApi;
  pathId:string;
  stepId:string;
  publicationId:string|null;
  attemptId:string|null;
  loading:ReactNode;
  onSelect:(publicationId:string,attemptId:string|null)=>void;
}
function ReadFailure({error,retry}:{error:StudioError;retry:()=>void}) {
  return <div role="alert" className="my-3 flex flex-wrap items-center gap-3">
    <p>{error.message}{error.retryAt && " Try again after "+new Date(error.retryAt).toLocaleTimeString()+"."}</p>
    <Button variant="outline" onClick={retry}>Retry</Button>
  </div>;
}
export function Evidence(props:EvidenceProps) {
  // Remount on a path or step transition so historic cursors and private rows are discarded.
  return <div>
    <h1 className="mb-6 text-[2rem] font-medium leading-tight">Attempt evidence</h1>
    <History key={JSON.stringify([props.pathId,props.stepId])} {...props}/>
  </div>;
}
function History({api,pathId,stepId,publicationId,attemptId,onSelect,loading}:EvidenceProps) {
  const history = useStudioRead("history:"+pathId,signal=>api.publications(pathId,signal));
  if (history.state==="error") return <ReadFailure error={history.error} retry={history.reload}/>;
  if (!history.data) return loading;
  if (!history.data.length) return <p>No published versions are available for this course.</p>;
  const publication = publicationId===null ? history.data[0] : history.data.find(p=>p.publication_id===publicationId);
  return <>
    <div className="mb-5 flex flex-wrap items-center gap-3">
      <Label htmlFor="attempt-publication">Publication</Label>
      <SelectField id="attempt-publication" className="w-64 max-w-full" placeholder="Select a publication"
        value={publication?.publication_id} onValueChange={id=>onSelect(id,null)} options={history.data.map(p=>({
          value: p.publication_id,
          label: `Version ${p.version_number} · ${new Date(p.published_at).toLocaleDateString()}`,
        }))} />
    </div>
    {publication ? <Cohort key={publication.publication_id} api={api} publication={publication} stepId={stepId}
      attemptId={attemptId} onSelect={id=>onSelect(publication.publication_id,id)}/> :
      <p role="alert">This publication is unavailable to this workspace. Choose another version.</p>}
  </>;
}
function Cohort({api,publication,stepId,attemptId,onSelect}:{
  api:EvidenceApi;publication:Publication;stepId:string;attemptId:string|null;onSelect:(id:string|null)=>void;
}) {
  const scope:EvidenceScope = {pathId:publication.path_id,stepId,publicationId:publication.publication_id};
  const key=JSON.stringify(scope);
  const [cursors,setCursors] = useState<(string|null)[]>([null]);
  const cursor=cursors.at(-1) ?? null;
  const stats=useStudioRead(key,signal=>api.stats(scope,signal));
  const page=useStudioRead(JSON.stringify([key,cursor]),signal=>api.attempts(scope,cursor,signal));
  const denied = [stats.error,page.error].find(e=>e && [401,403,404].includes(e.status));
  if (denied?.status === 404) return <p role="status">This step is unavailable in the selected publication. Choose a version that includes it.</p>;
  if (denied) return <ReadFailure error={denied} retry={()=>{stats.reload();page.reload();}}/>;
  return <>
    <section aria-labelledby="activity-heading" className="mb-4 rounded-xl border bg-secondary p-3 min-[711px]:p-5">
      <h2 id="activity-heading" className="text-xl font-medium">Step activity</h2>
      <p className="mt-1 text-sm text-muted-foreground">Original learner calls for this publication. Previews and replay attempts are excluded.</p>
      {stats.error ? <ReadFailure error={stats.error} retry={stats.reload}/> : !stats.data ? <p role="status">Loading activity…</p> : <>
        <dl className="my-4 flex flex-wrap gap-x-7 gap-y-2">
          {Object.entries({"Recorded attempts":stats.data.attempt_count,"In progress":stats.data.in_progress,
            "Ended by learner":stats.data.ended_by_student,"Ended automatically":stats.data.objectives_completed,
            "Interrupted":stats.data.interrupted,"Failed to start":stats.data.failed_to_start})
            .map(([label,count])=><div key={label}><dt className="text-sm text-muted-foreground">{label}</dt><dd className="text-xl">{count}</dd></div>)}
        </dl>
        {stats.data.objectives.length>0 && <>
          <div className="hidden overflow-x-auto min-[711px]:block"><table className="w-full text-left text-sm">
            <caption className="pb-2 text-left font-medium">Objective coverage</caption>
            <thead><tr>{["Objective",...Object.values(coverageColumns)].map(h=><th className="px-2 py-1" key={h} scope="col">{h}</th>)}</tr></thead>
            <tbody>{stats.data.objectives.map(o=><tr key={o.objective_id} className="border-t">
              <th scope="row" className="px-2 py-2 font-normal">{o.label}</th>{coverageKeys
                .map(key=><td className="px-2 py-2" key={key}>{o[key]}</td>)}
            </tr>)}</tbody>
          </table></div>
          <div className="min-[711px]:hidden">
            <h3 className="mb-2 font-medium">Objective coverage</h3>
            <ul className="space-y-2">{stats.data.objectives.map(o=><li key={o.objective_id} className="rounded-lg border bg-card p-3 wrap-anywhere">
              <p className="text-sm font-medium">{o.label}</p>
              <dl className="mt-2 grid grid-cols-2 gap-2 text-sm">{coverageKeys.map(key=><div key={key}>
                <dt className="text-muted-foreground">{coverageColumns[key]}</dt><dd>{o[key]}</dd>
              </div>)}</dl>
            </li>)}</ul>
          </div>
        </>}
      </>}
    </section>
    <section aria-labelledby="attempt-list-heading" className="rounded-xl border bg-secondary p-3 min-[711px]:p-5">
      <h2 id="attempt-list-heading" className="mb-3 text-xl font-medium">Recorded attempts</h2>
      {page.error ? <ReadFailure error={page.error} retry={page.reload}/> : !page.data ? <p role="status">Loading attempts…</p> : <>
        {!page.data.items.length && <p>No recorded attempts for this step in this publication.</p>}
        <ul className="space-y-2">{page.data.items.map(a=><li key={a.id}>
          <button type="button" aria-label={"Open attempt "+a.id} aria-pressed={a.id===attemptId}
            onClick={()=>onSelect(a.id)} className="flex w-full flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-lg border bg-card p-3 text-left transition-colors hover:bg-accent aria-pressed:border-mint max-[711px]:wrap-anywhere">
            <span><span className="block font-medium">{a.patient_name}</span>
              <span className="text-sm text-muted-foreground">{new Date(a.created_at).toLocaleString()} · {a.mode}</span></span>
            <span className="text-sm">{callOutcome(a)} · {words(a.review_status)}</span>
          </button>
        </li>)}</ul>
        {(cursors.length>1 || page.data.next_cursor!==null) &&
          <nav aria-label="Attempt pages" className="mt-4 flex flex-wrap items-center gap-3">
            <Button variant="outline" disabled={cursors.length===1} onClick={()=>setCursors(rows=>rows.slice(0,-1))}>Previous page</Button>
            <span aria-live="polite">Page {cursors.length}</span>
            <Button variant="outline" disabled={!page.data.next_cursor} onClick={()=>{
              const next = page.data.next_cursor;
              if (next) setCursors(rows=>[...rows,next]);
            }}>Next page</Button>
          </nav>}
      </>}
    </section>
    {attemptId && <AttemptEvidence key={attemptId} api={api} scope={scope} attemptId={attemptId} publicationNumber={publication.version_number}
      onChange={()=>{stats.reload();page.reload()}}/>}
  </>;
}
