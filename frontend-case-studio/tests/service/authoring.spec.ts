import { test, type Browser, type Locator, type Page, type TestInfo } from "@playwright/test"
import { characterSchema, draftViewSchema, publicationSchema } from "../../src/lib/contracts"
import { check, learn, provision, publicOnly, request } from "./driver"

type Setup = Awaited<ReturnType<typeof provision>>
type Gate = (stage:string)=>void

async function withEducators(browser:Browser, info:TestInfo,
  exercise:(editor:Page,other:Page,s:Setup,gate:Gate)=>Promise<void>) {
  const options={baseURL:info.project.use.baseURL,ignoreHTTPSErrors:true,serviceWorkers:"block" as const}
  const [a,b]=await Promise.all([browser.newContext(options),browser.newContext(options)])
  let stage="provision"
  try {
    const [editor,other]=await Promise.all([a.newPage(),b.newPage()])
    editor.setDefaultTimeout(8000)
    other.setDefaultTimeout(8000)
    const scope=await provision(other)
    await exercise(editor,other,scope,name=>{stage=name})
  } catch(error) {
    // Browser errors can include credentials, pending case values and private assessment text.
    const code=error instanceof Error && /^[a-z_\d]{1,50}$/.test(error.message) ? error.message : "action_failed"
    const line=error instanceof Error ? error.stack?.match(/authoring\.spec\.ts:(\d+):\d+/)?.[1] : undefined
    info.annotations.push({type:"gate",description:stage+" / "+code+(line?" / test line "+line:"")})
    throw new Error("Authoring check failed at "+stage+" ("+code+").")
  } finally { await Promise.all([a.close(),b.close()]) }
}

async function signIn(page:Page,s:Setup,step:string) {
  await page.goto("/builder/?"+new URLSearchParams({path:s.pathId,step}))
  await page.getByLabel("Educator credential",{exact:true}).fill(s.educator)
  await page.getByRole("button",{name:"Open workspace",exact:true}).click()
  await page.getByRole("heading",{name:s.opened.draft.title,exact:true}).waitFor()
}
const head=async(reader:Page,s:Setup)=>draftViewSchema.parse(await request(reader,s.educator,s.path+"/draft"))
const button=(scope:Page|Locator,name:string)=>scope.getByRole("button",{name,exact:true})
const field=(scope:Locator,name:string)=>scope.getByLabel(name,{exact:true})
async function chooseRadio(dialog:Locator,label:string) {
  const radio=dialog.getByRole("radio",{name:new RegExp(label)})
  check(await radio.count()===1,label==="Challenging"?"difficulty_unavailable":"character_unavailable")
  await radio.locator("xpath=ancestor::label[1]").click()
}
async function save(dialog:Locator,label:string) {
  await button(dialog,label).click()
  await dialog.waitFor({state:"hidden"})
}
async function openStep(page:Page) {
  await button(page,"Edit step").click()
  return page.getByRole("dialog",{name:"Edit practice step"})
}
async function confirmPublish(page:Page) {
  await button(page,"Publish path").click()
  const dialog=page.getByRole("alertdialog")
  await button(dialog,"Publish path").click()
  await dialog.waitFor({state:"hidden"})
}

test("Author a distinct case, repair its references, reorder practice and publish the exam",async({browser},info)=>{
  await withEducators(browser,info,async(editor,reader,s,gate)=>{
    const [first,second,exam]=s.opened.draft.steps
    await signIn(editor,s,second.id)
    gate("create_character")
    await editor.getByRole("navigation",{name:"Workspace"}).getByRole("link",{name:"Characters"}).click()
    await editor.getByRole("button", { name: "Add", exact: true }).click()
  await editor.getByRole("menuitem", { name: "Character" }).click()
    const settings=editor.getByRole("dialog",{name:"Character settings"})
    const patient="Sam Green"
    await field(settings,"Character name").fill(patient)
    await save(settings,"Save character")
    const people=characterSchema.array().parse(await request(reader,s.educator,"/v2/studio/characters"))
    const added=people.find(c=>c.name===patient)
    check(added,"character_saved")
    await editor.getByRole("navigation",{name:"Workspace"}).getByRole("link",{name:"Learning paths"}).click()
    await editor.getByRole("link",{name:s.opened.draft.title,exact:true}).click()
    await editor.getByRole("button",{name:new RegExp(second.title)}).click()
    const lesson=await openStep(editor)
    gate("author_case")
    await field(lesson,"Case title").fill("Explain the follow-up in your own words")
    gate("assign_new_character")
    await chooseRadio(lesson,patient)
    gate("set_difficulty")
    await chooseRadio(lesson,"Challenging")
    gate("fill_case")
    await lesson.getByText("Case content and assessment",{exact:true}).click()
    await button(lesson,"Create case").click()
    await field(lesson,"Public situation").fill("The patient is getting ready to leave an appointment.")
    await field(lesson,"Learner task").fill("Invite the patient to describe their next step.")
    await field(lesson,"Estimated minutes").fill("7")
    await field(lesson,"Patient’s situation").fill("ACTOR_PRIVATE The patient has a written follow-up plan.")
    await field(lesson,"Opening words").fill("There is one part of the plan I want to check.")
    await field(lesson,"Response to an unknown detail").fill("I did not ask about that.")
    await field(lesson,"Required patient identity (optional)").fill("Mara Weber")
    await lesson.getByText(/This case requires Mara Weber/).waitFor()
    await button(lesson,"Add reaction").click()
    const trigger="Asked to explain the next step"
    await field(lesson,"When this happens").fill(trigger)
    await field(lesson,"Patient response").fill("I can explain when I will contact the practice.")
    gate("reject_broken_reference")
    const [invalid]=await Promise.all([
      editor.waitForResponse(r=>new URL(r.url()).pathname===s.path+"/draft" && r.request().method()==="PUT"),
      button(lesson,"Save step").click(),
    ])
    check(invalid.status()===422 && (await head(reader,s)).draft_revision===s.opened.draft_revision,"broken_reference")
    const broken=button(lesson,"Remove broken references")
    check(await broken.count()===second.objectives.length,"visible_references")
    for (let i=0;i<second.objectives.length;i++) await broken.first().click()
    gate("author_rubric")
    for (let count=second.objectives.length;count>0;count--) await button(lesson,"Remove objective "+count).click()
    await button(lesson,"Add objective").click()
    const objective=lesson.getByRole("group",{name:"Objective 1",exact:true})
    const focus="Invite a teach-back of the agreed follow-up."
    await field(objective,"Public practice focus").fill(focus)
    await field(objective,"Observable action for full evidence").fill("Invite the patient to explain the agreed follow-up and clarify their account.")
    await field(objective,"Partial evidence").fill("Invite the patient to explain the plan without following up on their account.")
    await field(objective,"Opportunity to demonstrate").fill("The patient indicates that part of the plan needs clarification.")
    await objective.getByRole("checkbox",{name:trigger,exact:true}).check()
    await save(lesson,"Save step")
    const incomplete=await head(reader,s)
    const draftStep=incomplete.draft.steps.find(row=>row.id===second.id)!
    const authored=incomplete.draft.cases.find(c=>c.id===draftStep.case_id)!
    check(authored && authored.id!==second.case_id && draftStep.objectives.length===1 && draftStep.objectives[0].reaction_ids[0]===authored.reactions[0].id &&
      !second.objectives.some(o=>o.id===draftStep.objectives[0].id) && incomplete.checks.some(c=>c.path.endsWith("/character_id")),"authored_draft")
    gate("repair_identity")
    await button(editor,"Publish path").click()
    await button(editor.getByRole("alertdialog"),"Repair assignment").click()
    const repair=editor.getByRole("dialog",{name:"Edit practice step"})
    await repair.getByText("Case content and assessment",{exact:true}).click()
    await field(repair,"Required patient identity (optional)").fill(patient)
    await save(repair,"Save step")
    const repaired=await head(reader,s)
    check(!repaired.checks.length && repaired.draft.cases.find(c=>c.id===authored.id)?.revision===authored.revision+1,"case_revision")
    gate("reorder_and_exam")
    await button(editor,"Move earlier").click()
    await editor.getByText("Step moved.",{exact:true}).waitFor()
    await editor.getByRole("button",{name:new RegExp(exam.title)}).click()
    await button(editor,"Edit exam").click()
    const examSheet=editor.getByRole("dialog",{name:"Edit exam"})
    await examSheet.getByText("Learners see the criteria only after completing the call.").waitFor()
    await field(examSheet,"Private criterion 1").fill("EXAM_PRIVATE Recognize the patient's stated concern.")
    await save(examSheet,"Save exam")
    await confirmPublish(editor)
    const publication=await learn(reader,s.learner,s.pathId)
    check(publication.steps.map(m=>m.step_id).join() === [second.id,first.id,exam.id].join(),"published_order")
    const brief=publication.steps[0],last=publication.steps.at(-1)!
    check(brief.mode==="practice" && brief.patient_name===patient && brief.objectives.length===1 && brief.objectives[0]===focus &&
      brief.estimated_minutes===7 && last.mode==="exam" && !("objectives" in last),"published_briefs")
    const final=await head(reader,s)
    check(final.current_publication_id === publication.publication_id && final.draft.steps[0].character_id===added.id &&
      final.draft.steps[0].difficulty_override==="challenging" && final.draft.steps.at(-1)!.objectives[0].id===exam.objectives[0].id,
      "saved_assignment")
    const preview=await request(reader,s.educator,s.path+"/preview?draft_revision="+final.draft_revision)
    publicOnly(preview)
    gate("publish_character_contention")
    await button(editor,"Publish path").click()
    const confirmation=editor.getByRole("alertdialog")
    await confirmation.waitFor()
    await signIn(reader,s,second.id)
    await reader.getByRole("navigation",{name:"Workspace"}).getByRole("link",{name:"Characters"}).click()
    await button(reader,"Edit "+patient).click()
    const settingsAgain=reader.getByRole("dialog",{name:"Character settings"})
    await chooseRadio(settingsAgain,"Intermediate")
    await save(settingsAgain,"Save character")
    await button(confirmation,"Publish path").click()
    await confirmation.getByText("Review the latest character revision.").waitFor()
    const blocked=await head(reader,s)
    check(blocked.current_publication_id===publication.publication_id && blocked.draft_revision===final.draft_revision,"stale_reference_blocked")
    await button(confirmation,"Repair assignment").click()
    const changedEditor=editor.getByRole("dialog",{name:"Edit practice step"})
    await button(changedEditor,"Save step").click()
    await changedEditor.getByRole("heading",{name:"Updated character assignments"}).waitFor()
    await button(changedEditor,"Accept character updates").click()
    await save(changedEditor,"Save step")
    const reacknowledged=await head(reader,s)
    check(reacknowledged.draft.steps[0].character_revision===added.revision+1 &&
      reacknowledged.draft.steps[0].difficulty_override==="challenging" && !reacknowledged.checks.length &&
      reacknowledged.current_publication_id===publication.publication_id,"reviewed_new_default")
    const previous=await learn(reader,s.learner,s.pathId)
    check(JSON.stringify(previous)===JSON.stringify(publication),"previous_publication_intact")
    info.annotations.push({type:"proof",description:[s.pathId,authored.id,publication.publication_id].join(" · ")})
  })
})

test("Resolve simultaneous saved-draft changes and lost acknowledgements from committed writes",async({browser},info)=>{
  await withEducators(browser,info,async(left,right,s,gate)=>{
    const step=s.opened.draft.steps[0]
    await Promise.all([signIn(left,s,step.id),signIn(right,s,step.id)])
    const [a,b]=await Promise.all([openStep(left),openStep(right)])
    gate("conflicting_edits")
    await field(a,"Case title").fill("Review a typical morning")
    await field(b,"Case title").fill("Explore a typical morning")
    await save(a,"Save step")
    await button(b,"Save step").click()
    await b.getByText("Saved · Review a typical morning",{exact:true}).waitFor()
    await button(b,"Reapply my edits").click()
    const latest=await head(left,s)
    check(latest.draft_revision===s.opened.draft_revision+1 && latest.draft.steps[0].title==="Review a typical morning","prior_head")
    gate("lost_save_response")
    // Commit the browser's real request through a second same-origin page, then drop the
    // response at the original client. All reconciliation reads still reach the service.
    let committedWrites=0
    await right.route(url=>url.pathname===s.path+"/draft",async route=>{
      if (route.request().method()!=="PUT") {await route.continue();return}
      await request(left,s.educator,s.path+"/draft","PUT",route.request().postDataJSON())
      committedWrites++
      await route.abort("connectionreset")
    })
    await save(b,"Save step")
    const recovered=await head(left,s)
    check(committedWrites===1 && recovered.draft_revision===latest.draft_revision+1 && recovered.draft.steps[0].title==="Explore a typical morning","save_reconciled")
    gate("lost_publish_response")
    let acknowledgedId=""
    await right.route(url=>url.pathname===s.path+"/publications",async route=>{
      if (route.request().method()!=="POST") {await route.continue();return}
      const reply=publicationSchema.parse(await request(left,s.educator,s.path+"/publications","POST",route.request().postDataJSON()))
      acknowledgedId=reply.publication_id
      await route.abort("connectionreset")
    })
    await confirmPublish(right)
    const published=await learn(left,s.learner,s.pathId)
    const history=await request(left,s.educator,s.path+"/publications") as {items:unknown[]}
    check(acknowledgedId && published.publication_id===acknowledgedId && history.items.length===1 && published.steps[0].title===recovered.draft.steps[0].title,"publish_reconciled")
    info.annotations.push({type:"proof",description:s.pathId+" · "+acknowledgedId+" · revision "+recovered.draft_revision})
  })
})
