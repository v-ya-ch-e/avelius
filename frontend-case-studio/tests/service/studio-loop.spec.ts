import {test, type Browser, type BrowserContext, type Page, type TestInfo} from "@playwright/test";
import {detailSchema, draftViewSchema, publicPathSchema, publicationSchema, statsSchema} from "../../src/lib/contracts";
import {check, denied, end, learn, learnerDetailSchema, openCall, provision, publicOnly, request, review, start} from "./driver";

type Setup = Awaited<ReturnType<typeof provision>>;
type Gate = (name:string)=>void;
async function runFixture(browser:Browser,info:TestInfo,fn:(studio:Page,learner:Page,setup:Setup,gate:Gate)=>Promise<void>) {
  const contexts:BrowserContext[]=[];
  let stage="open_fixture";
  try {
    const options=info.project.use;
    for (let i=0;i<2;i++) contexts.push(await browser.newContext({
      baseURL:options.baseURL,ignoreHTTPSErrors:true,viewport:{width:1440,height:960},serviceWorkers:"block",
    }));
    const [studio,learner]=await Promise.all(contexts.map(c=>c.newPage()));
    studio.setDefaultTimeout(8000);
    learner.setDefaultTimeout(8000);
    const setup=await provision(learner);
    const gate:Gate=name=>{stage=name};
    await fn(studio,learner,setup,gate);
  } catch (cause) {
    // A Playwright action error may include credential input, private form values or transcript content.
    const safeCode=cause instanceof Error && /^[a-z_\d]{1,50}$/.test(cause.message) ? cause.message : "action_failed";
    info.annotations.push({type:"gate",description:stage+" / "+safeCode});
    throw new Error("Service check failed at "+stage+" ("+safeCode+").");
  } finally {
    await Promise.all(contexts.map(c=>c.close()));
  }
}
async function signIn(studio:Page,s:Setup,stepId:string) {
  await studio.goto("/builder/?path="+s.pathId+"&step="+stepId);
  await studio.getByLabel("Educator credential",{exact:true}).fill(s.educator);
  await studio.getByRole("button",{name:"Open workspace",exact:true}).click();
  await studio.getByRole("heading",{name:s.opened.draft.title,exact:true}).waitFor();
}
async function publish(studio:Page, path:string) {
  await studio.getByRole("button",{name:"Publish path",exact:true}).click();
  const dialog=studio.getByRole("alertdialog");
  const [reply]=await Promise.all([
    studio.waitForResponse(r=>new URL(r.url()).pathname===path+"/publications" && r.request().method()==="POST"),
    dialog.getByRole("button",{name:"Publish path",exact:true}).click(),
  ]);
  check(reply.ok(),"publication_rejected");
  const ack=publicationSchema.parse(await reply.json());
  await dialog.waitFor({state:"hidden"});
  return ack;
}
async function editStep(studio:Page,s:Setup,stepId:string,title:string,characterName?:string,difficulty?:string) {
  await studio.getByRole("button",{name:"Edit step",exact:true}).click();
  const dialog=studio.getByRole("dialog");
  await dialog.getByLabel("Case title",{exact:true}).fill(title);
  if (characterName) {
    const character=dialog.getByRole("radio",{name:new RegExp(characterName)});
    await character.locator("..").click();
  }
  if (difficulty) {
    const level=dialog.getByRole("radio",{name:difficulty,exact:true});
    await level.locator("..").click();
  }
  const [reply]=await Promise.all([
    studio.waitForResponse(r=>new URL(r.url()).pathname===s.path+"/draft" && r.request().method()==="PUT"),
    dialog.getByRole("button",{name:"Save step",exact:true}).click(),
  ]);
  check(reply.ok(),"save_rejected");
  const draft=draftViewSchema.parse(await reply.json());
  const step=draft.draft.steps.find(item=>item.id===stepId);
  check(step?.title===title,"step_save");
  await dialog.waitFor({state:"hidden"});
  return {step,draft};
}
test("Mara · publish, connect, republish and inspect original evidence",async({browser},info)=>{
  await runFixture(browser,info,async(studio,learner,s,gate)=>{
    const [mara,,exam]=s.opened.draft.steps;
    gate("sign_in_and_save");
    await signIn(studio,s,mara.id);
    const original=await editStep(studio,s,mara.id,"Understanding a working week");
    gate("preview_and_cancel");
    let starts=0;
    studio.on("request",r=>{if(r.method()==="POST" && /\/(attempts|previews)$/.test(new URL(r.url()).pathname)) starts++});
    const [reply]=await Promise.all([
      studio.waitForResponse(r=>new URL(r.url()).pathname===s.path+"/preview"),
      studio.getByRole("button",{name:"Learner preview",exact:true}).click(),
    ]);
    const projection=await reply.json();
    publicOnly(projection);
    const view=publicPathSchema.parse(projection);
    check(view.publication_id===null && view.steps[0].step_id===mara.id,"saved_preview");
    const preview=studio.getByRole("dialog",{name:"Learner preview"});
    await preview.getByText("Your objectives",{exact:true}).waitFor();
    await preview.getByRole("button",{name:/Unknown patient/}).click();
    await preview.getByText("Introduce yourself and let the patient tell you what brought them here.",{exact:true}).waitFor();
    check(!await preview.getByText("Your objectives",{exact:true}).count(),"preview_criteria");
    await preview.getByRole("button",{name:"Done"}).click();
    await studio.getByRole("button",{name:"Publish path",exact:true}).click();
    await studio.getByRole("alertdialog").getByRole("button",{name:"Cancel"}).click();
    const cancelled=draftViewSchema.parse(await request(learner,s.educator,s.path+"/draft"));
    check(!starts && cancelled.current_publication_id===null && cancelled.draft_revision===original.draft.draft_revision,"preview_side_effect");
    gate("publish_and_connect");
    const publication=await publish(studio,s.path);
    const first=await learn(learner,s.learner,s.pathId);
    check(first.publication_id===publication.publication_id,"learner_version");
    const initial=await start(learner,s.learner,first,mara.id);
    const call=await openCall(learner,s.learner,initial.attempt.id);
    let latest;
    try {
      gate("consumed_media_admission");
      check(await call.evaluate(c=>c.admissionSpent()),"media_ticket_reuse");
      gate("republish_during_call");
      const active=learnerDetailSchema.parse(await request(learner,s.learner,"/v2/attempts/"+initial.attempt.id));
      check(active.attempt.phase==="active","call_active");
      await editStep(studio,s,mara.id,"Routine after reassignment","Leyla Demir");
      gate("confirm_republication");
      const updated=await publish(studio,s.path);
      latest=await learn(learner,s.learner,s.pathId);
      check(latest.publication_id===updated.publication_id && latest.publication_id!==first.publication_id &&
        latest.steps[0].patient_name!==first.steps[0].patient_name,"republished_assignment");
      gate("fixture_exchange_and_end");
      for (let i=0;i<3;i++) await call.evaluate(c=>c.turn());
      await end(learner,s.learner,initial.attempt.id);
      check(await call.evaluate(c=>c.privateFree()),"call_projection");
    } finally { await call.evaluate(c=>c.close()); await call.dispose(); }
    gate("learner_feedback");
    const result=await review(learner,s.learner,initial.attempt.id);
    check(result.detail.attempt.publication_id===first.publication_id &&
      result.detail.attempt.draft_revision===original.draft.draft_revision && result.review.assessable_count>0,"original_pin");
    const citation=result.review.objectives.flatMap(o=>o.evidence)[0];
    check(citation && result.transcript.turns.some(t=>t.id===citation.turn_id && t.text.includes(citation.quote)),"grounded_turn");
    gate("historical_studio_evidence");
    await studio.goto("/attempts/?"+new URLSearchParams({path:s.pathId,step:mara.id}));
    await studio.getByLabel("Publication",{exact:true}).selectOption(publication.publication_id);
    await studio.getByRole("button",{name:"Open attempt "+initial.attempt.id,exact:true}).click();
    const turn=studio.locator("#turn-"+citation.turn_id);
    await turn.waitFor();
    const deep=s.path+"/steps/"+mara.id;
    const params="?publication_id="+publication.publication_id;
    const historical=detailSchema.parse(await request(learner,s.educator,deep+"/attempts/"+initial.attempt.id+params));
    const originalCase=original.draft.draft.cases.find(c=>c.id===original.step.case_id);
    check(historical.attempt.id===initial.attempt.id && historical.pin.path_id===s.pathId && historical.pin.step_id===mara.id &&
      historical.pin.publication_id===publication.publication_id && historical.pin.case_id===original.step.case_id &&
      historical.pin.case_revision===originalCase?.revision && historical.pin.character_id===original.step.character_id &&
      historical.pin.character_revision===original.step.character_revision && JSON.stringify(historical.review)===JSON.stringify(result.review) &&
      result.review.objectives.every(o=>original.step.objectives.some(authored=>authored.id===o.objective_id)),"educator_pin");
    const displayed:Record<string,string|number>={"Attempt ID":initial.attempt.id,"Publication ID":publication.publication_id,
      "Step ID":mara.id,"Case ID":historical.pin.case_id,"Case revision":historical.pin.case_revision,
      "Character ID":historical.pin.character_id,"Character revision":historical.pin.character_revision,
      "Published rubric":"Version "+publication.version_number+" · step "+mara.id,
      "Reviewer policy":historical.pin.reviewer_policy_version,"Transcript revision":result.review.transcript_revision};
    for (const [term,value] of Object.entries(displayed)) {
      const dd=studio.getByText(term,{exact:true}).locator("..").locator("dd");
      check(await dd.innerText()===String(value),"displayed_pin");
    }
    await studio.getByRole("link",{name:"“"+citation.quote+"”",exact:true}).first().click();
    check(await turn.locator("mark").innerText()===citation.quote,"linked_evidence");
    gate("fresh_start_and_scope");
    const counts=statsSchema.parse(await request(learner,s.educator,deep+"/stats"+params));
    check(counts.attempt_count===1,"preview_counts");
    const fresh=await start(learner,s.learner,latest,mara.id);
    check(fresh.attempt.id!==initial.attempt.id && fresh.attempt.patient_name!==initial.attempt.patient_name &&
      fresh.attempt.publication_id===latest.publication_id,"fresh_assignment");
    await end(learner,s.learner,fresh.attempt.id);
    await denied(learner,s.learner,s.path+"/draft");
    info.annotations.push({type:"proof",description:[s.pathId,publication.publication_id,initial.attempt.id,
      "revision "+result.transcript.revision,citation.turn_id].join(" · ")});
  });
});
test("Leyla teach-back and post-completion exam criteria",async({browser},info)=>{
  await runFixture(browser,info,async(studio,learner,s,gate)=>{
    const [mara,leyla,exam]=s.opened.draft.steps;
    gate("second_assignment");
    await signIn(studio,s,leyla.id);
    const authored=await editStep(studio,s,leyla.id,"Planning the next appointment","Mara Weber","Challenging");
    check(authored.step.difficulty_override==="challenging" && authored.step.case_id===leyla.case_id &&
      JSON.stringify(authored.step.objectives)===JSON.stringify(leyla.objectives),"case_and_rubric");
    const publication=await publish(studio,s.path);
    const path=await learn(learner,s.learner,s.pathId);
    check(path.publication_id===publication.publication_id,"second_publication");
    const prerequisite=await start(learner,s.learner,path,mara.id);
    const call=await openCall(learner,s.learner,prerequisite.attempt.id);
    try {
      for (let turn=0;turn<3;turn++) await call.evaluate(c=>c.turn());
      await end(learner,s.learner,prerequisite.attempt.id);
    } finally { await call.evaluate(c=>c.close()); await call.dispose(); }
    const result=await review(learner,s.learner,prerequisite.attempt.id);
    check((result.review.score_percent ?? 0)>=50,"passed_prerequisite");
    for (const [index,step] of [leyla,exam].entries()) {
      gate(index===0?"teach_back_feedback":"exam_pre_call");
      const {attempt,brief}=await start(learner,s.learner,path,step.id);
      check(!index ? attempt.patient_name==="Mara Weber" : brief.mode==="exam" && !("objectives" in brief),"mode_brief");
      const session=await openCall(learner,s.learner,attempt.id);
      try {
        const active=await request(learner,s.learner,"/v2/attempts/"+attempt.id);
        publicOnly(active);
        check(learnerDetailSchema.parse(active).review===null,"feedback_before_end");
        for (let i=0;i<(index?3:2);i++) await session.evaluate(c=>c.turn());
        publicOnly(await request(learner,s.learner,"/v2/attempts/"+attempt.id+"/transcript"));
        check(await session.evaluate(c=>c.privateFree()),"private_media");
        await end(learner,s.learner,attempt.id);
      } finally {await session.evaluate(c=>c.close());await session.dispose();}
      gate(index===0?"teach_back_review":"exam_completed_review");
      const assessed=await review(learner,s.learner,attempt.id);
      check(assessed.review.objectives.every(o=>step.objectives.some(authored=>authored.id===o.objective_id)),"authored_criteria");
      if (index) check(assessed.review.score_percent===83 && assessed.review.demonstrated_count===2 &&
        assessed.review.assessable_count===3 && JSON.stringify(assessed.review.criteria).includes("EXAM_PRIVATE"),"exam_disclosure");
      else check(assessed.review.demonstrated_count===2 && assessed.review.score_percent===100,"teach_back_rubric");
      const count=statsSchema.parse(await request(learner,s.educator,s.path+"/steps/"+step.id+"/stats?publication_id="+publication.publication_id));
      check(count.attempt_count===1 && count.objectives.length===step.objectives.length,"pinned_coverage");
      info.annotations.push({type:"proof",description:attempt.id+" · revision "+assessed.transcript.revision});
    }
  });
});
