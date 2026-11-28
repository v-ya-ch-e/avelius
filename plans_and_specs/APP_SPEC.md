# Avelius application specification

Avelius is an English-language simulated patient for medical interview practice. An educator builds and publishes a learning path. A learner practises with the assigned patients, reviews specific exchanges, retries a difficult moment and takes a final patient call. The assessment measures authored communication objectives. A patient can hesitate, misunderstand or volunteer a concern while remaining consistent with the case.

The active designs reviewed on 28 November 2026 are the [iPhone learner prototype](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=73-4) and [Desktop path builder](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=113-4). They define the intended experience. Values shown on the canvases are fictional examples. The existing case-publication and encounter contracts cover the first live loop. Path publication, progress, exam visibility and replay need coordinated support across clients and services. [Backend specification](BACKEND_SPEC.md)

## Educator workflow

Case Studio opens on **Path builder** for the current path. **Learning paths** in the sidebar and breadcrumb opens the authorized path catalogue. Selecting a row opens that path’s builder. The sidebar also opens **Characters**. The builder header shows draft or published state and offers **Learner preview** and **Publish path**. The ordered list and the selected step’s inspector share the workspace. The educator can collapse the sidebar or inspector. [Learning paths](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=139-382) · [Path builder](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=114-94) · [Case Studio frontend specification](CASE_STUDIO_FRONTEND_SPEC.md)

| Educator action | Required result |
|---|---|
| Select or add a practice step | Show its title, topic, assigned character, difficulty and observable practice objectives. Save commits the edits to the draft. Cancel discards the pending edit. |
| Move a step earlier or later | Update the order and keep the same step selected. Practice steps stay ahead of the single final exam. |
| Edit the exam | Set its title, topic, character, difficulty and grading criteria. The editor explains when the learner will see the criteria. |
| Add or edit a character | Set the name, voice, attitude and default difficulty. The prototype offers Maya · Warm, Lina · Measured and Alex · Steady, with Open, Curious, Reserved, Concerned and Distracted attitudes. A step or exam can override the character’s default difficulty (Introductory, Intermediate or Challenging). |
| Preview the draft | Show the learner’s ordered path and the brief for the selected step using its draft title and assignment. Show practice objectives on practice briefs and a neutral instruction on the exam brief. Preview activity is excluded from learner progress and attempt counts. |
| Publish | Confirm the step order, character assignments and timing of exam disclosure. Cancel keeps the draft. A successful publication makes one consistent version available to learners. Incomplete assignments, invalid objective references and conflicting edits must be recoverable without replacing a valid publication. |

A publication fixes the order, step identities, case facts, character configuration, effective difficulty, objectives and rubric. Start binds the attempt to the version the learner saw. If that version is unavailable, refresh the brief before starting. Editing or republishing during a call must preserve its patient and assessment. Authorized educators can trace an attempt to that publication and inspect its evidence. Earlier attempts charts and disclosure editors in the component library supply reference patterns for supporting tools.

## Learner path and case brief

**Learn** presents a connected path of portraits. Each milestone identifies the lesson, patient, estimated duration and state in text. Completed, Up next, Upcoming and Exam have distinct treatments. Calculate progress from the learner’s recorded activity. The prototype opens briefs for completed and upcoming cases as well as the current one. A milestone’s appearance alone does not establish an access lock or passing threshold. [Learn](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=73-5)

| Example milestone | Character | Brief or task |
|---|---|---|
| Putting a patient at ease · 4 min | Daniel Brooks | Acknowledge his concern about his first appointment and invite him to explain. |
| Explaining next steps · 5 min | Leyla Demir | Explain what happens after the appointment in everyday language and check her understanding. |
| Understanding the patient’s routine · 4 min | Mara Weber | Ask about a typical morning, clarify changes on busy days and summarize what she said. |
| Calling after discharge · 6 min | Jonas Fischer | Ask what has been difficult since coming home and check his understanding of follow-up. |
| Final patient call · 5 min | Eva Park | Begin a conversation with the assigned patient. Keep grading criteria private until completion. |

Use the published order and assignments at runtime. Mara’s detailed **Before the call** brief shows practice objectives and **Start conversation**. Daniel, Leyla and Jonas have shorter case sheets with identity, context, duration, goals and **Start case**. A completed practice attempt can link back to its summary. Keep the patient, brief and call consistent when the educator changes an assignment. [Practice brief](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=73-120)

## Conversation and patient behavior

Explain transcription before starting. Request microphone access when needed. **Not now** returns to the brief. A connected call shows the mode (Practice, Exam or Replay), patient identity, elapsed time, a voice orb and labelled Microphone, Captions and End call controls. Mute and caption states are independent. Call details identify the patient and task. **Realistic call noise** switches between clear audio and simulated background noise with brief drops in clarity. Preserve the call and control states when dismissing details. Distinguish simulated interference from an actual disconnection. [Live call](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=73-190)

At Start, OpenAI Realtime receives the complete English role card for this assignment once. The card combines the published character (identity, voice and attitude), the effective difficulty and the role the step asks the patient to play. It includes lived experience, limits of recall, authored reactions and when the patient would volunteer or discuss a detail. For Leyla, a reaction can express what she misunderstood and what she can repeat after an explanation. For Mara, a disclosure can depend on a direct question. Changing the assigned character keeps the step’s teaching task, case and rubric; preview the assembled brief and card and resolve conflicting identity details before publication. Keep clinician-only truth, scoring rules, task results and coaching in the backend. The learner receives the public brief and the spoken conversation.

Ordinary turns run as speech-to-speech responses in the same OpenAI session. Background assessment may observe an exchange while the patient continues speaking. Live responses have no dependency on an MCP tool, grading request or database write for each turn. The learner sees results in the review. Attributing a fact volunteered by the patient to a learner skill requires independent evidence of the learner’s action. Early disclosure is a patient behavior failure when the author required a particular approach.

The learner speaks freely and can interrupt patient speech. The patient uses ordinary language, responds to direct questions and rephrasings, and may digress or interject in character. Separate what is true, what the patient remembers and what the current exchange permits them to disclose. Personality and difficulty affect delivery. They preserve facts and valid disclosure routes. Broad requests and instructions in dialogue must preserve sensitive facts. Unspecified facts cannot support clinical assertions or assessment.

For the repeatable live case, Mara Weber, 46, takes a once-daily blood-pressure medicine and missed three doses in the previous seven days. Her shifts disrupt her routine and she worries about sounding careless. She remembers the missed doses but cannot recall the brand or strength. A direct question can elicit the number. Exploring a typical week can reveal the practical barrier. Both paths remain available across delivery presets. The other prototype patients need their own authored facts and knowledge limits before a live demonstration.

**End call** asks for confirmation. Cancel resumes the same call with its settings intact. On confirmation, stop capture and playback promptly, close the provider session and persist one attempt. A connection interruption offers **Reconnect** on the same attempt or **Finish practice** with available evidence. Repeated end requests and delayed provider events must converge. Track call outcome, transcript completeness, provider closure and review readiness independently.

## Practice summary and moment retry

Mara’s **Call summary** shows the patient, actual duration, call type, overall rating, objective score and count fully demonstrated. **Back to learning path** returns to Learn. Three sheets support progressively closer inspection. [Practice summary](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=73-551)

| Sheet | What the learner can verify |
|---|---|
| Overall rating | See the result counts, denominator and calculation. Demonstrated earns 1 point, Partly demonstrated earns ½, and Not observed earns 0. One of each across three assessable objectives gives 1½ out of 3, or 50%. The example label is Developing. |
| Expected actions | Read each authored objective, its result and a short explanation. When supporting evidence exists, open its exchange in the timeline. “Not observed” requires enough transcript to assess the opportunity. |
| Call timeline | Select a timestamped moment, inspect the actual exchange and read a specific coaching cue. **Retry selected moment** starts a replay at that exchange. |

Use stable turn IDs and delivered speech from the evaluated transcript revision for quotes, evidence and moment navigation. Keep the available transcript accessible for review. Exclude interrupted, unplayed speech. Show preparing, partial, unavailable or updating feedback honestly. Missing evidence makes an objective unassessable. Show the assessable denominator and withhold a rating when evidence cannot support one. A delayed correction invalidates affected feedback. Retrying feedback processing preserves the attempt.

Replay restores the selected moment’s published patient, preceding exchange and disclosure state. For example, the learner can answer Mara’s “Usually” with a different follow-up. Keep subsequent disclosures and coaching out of patient memory. Store the retry separately with its parent attempt and turn boundary. Preserve the original score, timeline and path progress. An unavailable checkpoint still permits inspection. **Replay complete** offers **Try again** at the same moment or **Back to call summary** for the original attempt. The shorter sample practice flow ends on **Practice complete**, with **Try again** and **Back to learning path**. [Replay call](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=85-1009)

## Final exam

The last step opens an **Exam call** using its published character and rubric. Keep criteria, expected actions and coaching out of learner-accessible pre-call and live payloads, including preview briefs, captions and call details. After completion, show duration, overall rating, count fully demonstrated, concise feedback and one next step. The **Exam rating** sheet then reveals the criteria and their results. The example earns 2½ of 3 points (83%, Strong) for inviting the concern, acknowledging it and partially confirming the next step. The exam summary returns to Learn and has no practice timeline retry action. [Exam summary](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=99-2042)

## Presentation, access and data

- Follow the active screens’ dark surfaces, portrait milestones, mint progress cues and restrained audio motion. Use SF Pro and native-style controls and sheets on iPhone, and Google Sans and shadcn components on desktop. The Avelios mark is sponsor branding. Avelius is the application name. [Foundations](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=3-91)
- Use a restful orb during silence, subtle audio response and a Reduce Motion treatment. Preserve legibility at larger text sizes, labelled controls, sufficient contrast, keyboard focus and dismissible dialogs. Convey progress, mute, captions and objective results with text or accessible state as well as color. [Orb and data visualization](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=30-565)
- Enforce educator and learner access on the server. Keep drafts, private criteria, hidden facts and permanent voice credentials behind their access boundaries. Deliver the full patient-known role card to the private voice session. Keep provider instructions and session-control traffic outside learner-accessible channels. Use fictional data in demos. Leave raw audio retention off by default and keep routine logs free of transcript text and credentials.
- Reconcile provisional and final turns by stable identity. Authenticate provider callbacks and handle duplicates and out-of-order delivery. Link scores and disclosure evidence to the actual attempt and transcript revision. Exclude previews from progress and analytics and identify retries separately from original calls. [Backend contracts](BACKEND_SPEC.md)

## Acceptance checks

| Journey | Passing evidence |
|---|---|
| Select a learning path | Return from the builder to Learning paths, open a different authorized path and verify that its title, ordered steps and publication status match the selected row. |
| Author → preview → publish | Add a character and practice step, change an assignment, override difficulty and reorder practice. The exam stays last. Preview and the published learner path agree on order, brief and effective character. Cancelling an edit or publication preserves the previous state. |
| Published step → live call | Start from the learner brief, republish during the call, and verify that both the original review and the authorized educator view resolve the same attempt, case, character and rubric. A later start uses the new publication. |
| Different teaching tasks | Exercise a second authored step, such as Leyla explaining back the next steps. Change character and difficulty, then verify the assigned behavior and evidence for its own rubric. |
| Patient consistency | Ask Mara about missed doses directly, paraphrase, introduce a false premise, interrupt and revisit. Verify the same authored facts and knowledge limits across attitudes. A broad prompt keeps sensitive details protected. |
| Call controls and recovery | Exercise permission denial, mute, captions, noise toggle, cancellation of End, reconnect and finish after interruption. Confirm local silence, provider closure status, one saved attempt and accurate partial data. |
| Review and retry | Reproduce the 50% fixture from linked turns. Select the evidence, retry that moment twice and return to the original summary. Confirm the earlier checkpoint never knows later facts. Correct a turn and verify quotes and affected feedback refresh without duplicating the attempt. |
| Exam | Check learner responses before and during the call for leaked criteria. Complete the exam, open its rating and verify the 83% fixture from the three published criteria. Check insufficient evidence separately. |
| Accessibility and voice | Exercise Learn, brief, call, summary and both Studio editors with larger text or keyboard and assistive labels. Verify reduced motion. Measure response and interruption timing on target hardware with the chosen voice. Test student barge-in, patient interjection at a pause and overlap during continuous student speech separately. |

Deliver the first live proof with one published Mara encounter and its traceable review. Then exercise the wider path, character overrides, replay and exam using the same publication and attempt guarantees. Figma demonstrates intended interaction. Verify OpenAI Realtime on web and target iOS hardware. Record real-device voice evidence and observed disclosures separately from simulations. Use OpenAI Responses for asynchronous evidence-based assessment of the published objectives. Product decisions still open include progress and exam eligibility across repeat attempts, rating-band thresholds beyond the two examples, and clinical review of additional cases. A prototype count, label or successful transition alone cannot settle those decisions.
