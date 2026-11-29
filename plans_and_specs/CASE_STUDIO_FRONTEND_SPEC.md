# Case Studio frontend specification

Case Studio is the English-language desktop workspace where a professor prepares a medical interview course. The unit learners receive is a **published course**. The educator arranges its practice steps, assigns a character and communication objectives to each, configures the final exam, reviews the saved assignments and publishes. The educator can later inspect the evidence from a learner’s actual call.

The [application specification](APP_SPEC.md) governs product behavior. [Figma page 06 · Desktop course builder](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=113-4) defines the English labels, layout and interactions. The linked frames were inspected on 28 November 2026. Use them as visual references and apply the course hierarchy and labels specified here. The [backend specification](BACKEND_SPEC.md) defines target service behavior. This document describes the web client to build against that target.

## Workspace and navigation

| Screen in page 06 | Entry and result |
|---|---|
| [Course builder](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=114-94) | Default workspace for the current authorized course. Select a row to inspect it, add or edit a practice step, edit the final exam, change order or publish. The header shows status and **Publish course**. |
| [Courses](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=139-382) | Open from the sidebar. Choosing a row opens that course’s builder. **Add course** opens the creation form here. Use this screen on entry when a course still needs to be chosen. |
| [Characters](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=114-95) | Open from the sidebar. Browse reusable patient identities and their defaults. **Add character** and each card’s edit button open character settings. |
| [Edit practice step](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=114-96) | Right-hand sheet opened by **Add practice step** or **Edit step** for a practice row. **Save step** returns to the builder with the saved row selected. |
| [Edit exam](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=114-97) | Editing the exam row opens its sheet. **Save exam** updates the final step and its private criteria. |
| [Edit character](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=114-98) | The **Character settings** sheet edits one catalogue entry. **Save character** returns to its card. |
| [Publish course](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=114-100) | The builder header opens **Publish this course?**. **Cancel** returns to the draft. Confirming **Publish course** publishes the reviewed revision. |

The desktop shell has a left sidebar with the Avelios sponsor mark, **Courses**, **Characters** and the signed-in educator account menu. Keep **Courses** active while a course is open. The builder breadcrumb shows **Courses** and the open course title. Use the lesson list and inspector to navigate within the course. The Attempts breadcrumb returns to the selected step. Clicking a lesson title opens the lesson level. The **Courses** sidebar link from **Characters** resumes the last open authorized course and its selected lesson or step in that tab, including after a reload. The **Courses** breadcrumb always opens the catalogue. Resolve saved identities against current access and recover to an available level when an item is removed. Clear the saved location on sign-out.

### Choose a course

The catalogue shows one selectable row per authorized course. **Course** contains its title and description. **Structure** gives the practice count and exam count for the displayed revision. **Status** shows **Draft** or **Published**. The chevron and the course name open the same destination. *Conversation skills*, *Discharge conversations* and *Shared decisions* illustrate three distinct courses. Counts, content and permissions come from the service. While loading, show a pending state. A successful empty response explains that no courses are assigned to this workspace. A failed read offers retry.

### Arrange the lessons

Show the course title above two panels, **Lessons** and **Step details**. Separate lessons with a single rule and indent their steps. Use a tinted background and a leading marker for the selected lesson or step, and expose the selection to assistive technology. Each lesson header names the lesson and provides its step count, an **Add step** action and a menu to edit the title and description or remove an empty lesson. Display saved descriptions above their lessons’ steps. Place each lesson drag handle next to its heading and each practice drag handle inside its indented row wherever reordering is available. The inspector shows which lesson contains the selected step. A practice row shows its ordinal within the lesson, case title, character name and **Practice** badge. The single final row uses the **E** marker and **Exam** badge. The inspector shows mode, title, topic, assigned character, effective difficulty and either practice objectives or exam grading criteria. Collapsing and reopening the inspector preserves the selection. The prototype opens on Mara in one example. Use the existing selection or the first available step for a newly opened course.

| Action | Draft behavior |
|---|---|
| Add practice | Open a practice sheet for the chosen lesson. Save appends the step to that lesson, ahead of its exam if present, and selects it. Cancel creates no row. |
| Move to another lesson | Change the step’s **Lesson** in the editor. Save preserves the step ID and appends it to the destination lesson’s practice steps, or places it last in that lesson if it is the exam. |
| Select and edit | Opening a sheet copies the values for that step. On success the row and inspector reflect the returned revision. Preserve identity when a title changes or another step uses the same character. |
| Describe a lesson | **Add lesson** and **Edit lesson** accept an optional description up to 400 characters. Ask the educator to explain the lesson’s purpose, intended outcome and expected prior knowledge. |
| Drag a lesson or practice step | Show a full-width insertion line for lessons and an indented insertion line for steps. Save the ordered draft on drop. Drag a practice step within or across lessons, including into an empty lesson. When lessons change order, keep the exam at the end of the new final lesson. Preserve stable IDs, selection and keyboard focus and recalculate ordinals. Cancel or drop outside to keep the current order. On save failure restore the last confirmed order and show the error. |
| Select exam | Offer **Conversation type** in the step editor. Choosing **Exam** places the step last in the final lesson. Selecting **Exam** on another step offers **Replace final exam**. One draft save moves the new exam last and switches the previous exam to practice, clearing its private criteria and resetting its learner task. Keep the exam outside the reorder range. A provisioned course needs an editable final-exam slot even when its assignment is incomplete. An invalid structure blocks publication and identifies the required repair. |

With the keyboard, focus a handle and press **Space** or **Enter** to pick up its item. The arrow keys choose a position and **Space** or **Enter** drops it. **Escape** cancels. Announce the target position and save result. Treat the step’s stable ID as its identity throughout selection, reordering and publication. The additional practice row in the prototype demonstrates insertion. Its position, character and the number of rows are example data.

## Configure a practice step or exam

Both editing sheets use the same field order, a scrollable form and a reachable footer. **Cancel** discards the pending edit. **Save step** or **Save exam** submits against the revision the educator opened. Keep entries available after an error. Closing or navigating away from a changed form must let the educator keep editing or explicitly discard their work.

Use the shared themed drop-down for lesson, case and suggestion selections. Conversation type, topic, character and difficulty show focus and selected states on their choice controls. Use short transitions for choice changes and newly revealed content, with reduced motion support.

| Field | Practice | Final exam |
|---|---|---|
| Case title | Editable learner-facing title, used in the list, inspector and brief. | Same field on the final milestone and exam brief. |
| Lesson | Choose the lesson that contains the step. | Choose the lesson that contains the exam. The published exam must be the last step of the final lesson. |
| Topic | Single selection. The design offers **Opening a call**, **Daily routines**, **Follow-up** and **Next steps**. Choosing a topic can suggest a matching title. Let the educator retain a title they have written. | The first illustrated topic is **Patient concern**. The same editing rules apply. Review the title, topic and public task for accidental disclosure of the criteria. |
| Assigned character | Select one authorized character by portrait and name. A check and selected state identify the current choice. Use initials if its portrait is unavailable. | Same control, including characters the educator has added. |
| Difficulty | Start from the assigned character’s default. Offer **Introductory**, **Intermediate**, **Challenging**. An explicit selection applies to this step. Allow a return to the character default. | Same inheritance and override behavior. |
| Objectives or criteria | **Practice objectives** describes observable learner actions. Suggestions include **Open and listen**, **Clarify and summarize**, **Confirm next steps**. Learners see public practice focus in their brief. | **Exam grading criteria** is educator-only before completion. Suggestions include **Acknowledge concern**, **Confirm next steps**, **Clarify and summarize**. Show “Learners see the criteria only after completing the call.” |

A new character assignment starts with the new character’s default difficulty, as in the prototype. Show the resulting level before Save and allow an override in the same edit. Persist whether the level is inherited, even when the selected value equals the default. When a character default is revised, show its effect on inheriting draft assignments and preserve explicit overrides. A confirmed publication freezes the effective value.

### What the educator is authoring

The **character** supplies identity, portrait, voice, attitude and default difficulty. The **case** supplies the fictional clinical situation, public brief, task, estimated duration, what the patient knows, uncertainties and conditions for disclosure or a conversational reaction. A **step** binds a case and character to a teaching task and rubric. Changing the character preserves the case, task and rubric. Changing the topic or a suggestion previews the new wording in the form. Save is the point at which the educator commits the edit.

Page 06 shows the everyday controls. The following content must also be reachable from the relevant step editor when configuring or repairing an assignment. Use a secondary, educator-only detail view within that editing flow. The precise layout of this view is open.

- **Case and brief.** Choose the authored case or prepare a distinct case revision. Edit its learner-safe situation, task and positive estimated duration. Keep the patient’s lived experience, limits of recall, disclosure conditions and reactions distinct from clinician-only truth. A step about explaining follow-up can use a misconception and a teach-back response.
- **Assessment.** Allow a variable number of individually editable objectives with stable IDs. Each has an observable action, full and partial evidence criteria, an opportunity to demonstrate it and any applicable references to this case’s facts or reactions. Each practice objective also has public focus wording. Let the author add, edit and remove entries while retaining IDs for the others. A suggestion supplies editable wording. Review a change to existing criteria before replacing them. A suggested sentence containing several actions does not itself define the number of scored objectives.
- **Assignment review.** Show the assembled public brief and an educator-only review of the patient-known content for this case, character and effective difficulty. Identify conflicting names, unavailable voice or broken references at the field that needs attention. The service retains the compiled provider instructions and assessor inputs.

For example, Mara’s practice brief can invite the learner to explore a typical morning, clarify changes and summarize. Her missed doses and worry about sounding careless belong to the authored case. Reassigning her step changes who plays the patient and how they speak. The disclosure routes and assessed actions remain attached to the step. In a second step, Leyla can repeat her understanding of the plan after an explanation. The educator must be able to author and verify that different reaction and rubric. Additional cases need clinical review before live demonstration. [Patient behavior and examples](APP_SPEC.md#conversation-and-patient-behavior)

## Manage characters

At desktop width, **Characters** shows a three-column grid. Each card has a portrait or initials, full name, a labelled edit button and chips for voice, attitude and default difficulty. **Add character** opens the same sheet as edit with new-entry values. Require a nonblank name, available voice, attitude and default difficulty. Use a stable character ID to distinguish entries and keep assignments valid after renaming.

In **Character settings**, present **Character name**, **Voice**, **Attitude**, then **Default difficulty**. Show voice, attitude and difficulty as choice buttons with the selection shown on the button. Animate the choice and press states while respecting reduced motion. The design illustrates *Maya · Warm*, *Lina · Measured* and *Alex · Steady* and the attitudes *Open*, *Curious*, *Reserved*, *Concerned* and *Distracted*. Bind voice choices to the authorized catalogue and display their human-readable labels. Explain that each practice step or exam can override the default. Saving returns the confirmed character revision and makes it available in assignment pickers. Cancelling leaves the catalogue intact. An empty catalogue provides **Add character**. Handle a missing portrait with initials and an unavailable assigned voice with an actionable validation message.

Give each voice a keyboard-operable control to play and stop a short AI-generated sample of the matching provider voice. Play one sample at a time and stop playback when the sheet closes. Sampling preserves the current selection, requires no live encounter and provides an actionable message if playback fails.

## Publication

The header status describes the saved working version. Show **Published** when it matches the current publication, including referenced content. Show **Draft** before the first publication and after publishable content changes. Where a previous version is live, identify it so the educator knows what learners can still open. Keep unsaved form changes and pending requests distinguishable from either status.

1. **Publish course** opens a confirmation for the saved draft the educator inspected. The builder and confirmation together identify the course, lesson and step order, assignments and timing of exam disclosure. Resolve pending edits before offering confirmation. **Cancel** closes the dialog and retains the saved draft.
2. Confirm against the expected draft and referenced revisions. Require complete assignments, resolvable case and voice revisions, coherent patient identity and knowledge, valid objective references and observable criteria, no empty lessons and one exam in the final position. Return blocking issues with the step and field the educator can fix. A structurally valid, incomplete draft can be saved for later work.
3. Submit once while pending. Show **Published** only after the service confirms the immutable publication. A duplicate click, a concurrent publish of the same revision or a retry after response loss must resolve to one version. If the result is uncertain, reload publication metadata for that revision before retrying.
4. A successful version fixes lesson names, descriptions, membership and order, step IDs, assignments, case and character revisions, effective difficulty, briefs and rubrics together. A failed validation or conflict keeps the last good publication live. Editing or republishing during a call leaves that attempt and its review pinned. A learner starting from a superseded brief must refresh it before starting on the new version.

## Frontend and service contract

Studio uses the authenticated v2 contract for workspace discovery, draft authoring, publication and evidence. [Studio API](../docs/studio-contracts.md)

| Frontend operation | Data or guarantee required from the target service |
|---|---|
| Enter workspace / choose path | Cases supplies the authorized current path if one exists and a catalogue with stable path ID, title, description, structure counts and working/publication status. The catalogue is served at `GET /v2/studio/paths`. |
| Load, save or reorder draft | `GET/PUT /v2/studio/paths/{path}/draft` returns the authoritative revision, publication relationship, ordered lessons and steps with IDs, assignments, rubric references and readiness issues. Supply the base revision on save. Support case and rubric edits for different steps. |
| List and edit characters | `/v2/studio/characters` supports list/create and `/v2/studio/characters/{id}` supports read/update with revision checks. Supply authorized voice and portrait choices and indicate when a referenced revision has changed. Exact asset catalogue delivery is an integration detail. |
| Publish | `POST/GET /v2/studio/paths/{path}/publications` confirms or looks up the immutable result. Return the path ID, publication ID and source revision so the UI can reconcile response loss. |
| Handoff to Learn and inspect an attempt | Learn reads the published path and brief. Encounters pins the publication and step at Start and provides attempt detail, transcript by revision, and educator attempts/stats scoped to path, step and publication. [Attempt and progress contract](BACKEND_SPEC.md#3-http-contract) |

Keep a sheet’s pending values separate from the confirmed draft and from the current publication. Scope reads and late responses to the requested course, step and revision so switching paths cannot display or save another path’s data. Shared character edits can race with draft saves and publication. Refresh the affected assignment and require the educator to review it before publishing a changed combination.

| State | Required browser behavior |
|---|---|
| Loading, empty, unavailable | Keep layout and navigation stable. Show true zero counts only after a successful read. A catalogue or analytics failure must distinguish unavailable data from an empty result. |
| Invalid fields or publication blocked (422) | Keep the form open or return to the affected step. Present a short summary, link each issue to its field and preserve entered values. Distinguish a malformed save from a saved draft that still needs work. |
| Stale base or changed assignment (409) | Preserve local values and fetch the current revision. Identify conflicting fields or order, let the educator reapply or discard their edits against the new head, then save again. Refresh publication confirmation if its inputs changed. |
| Session expired (401), forbidden (403), inaccessible (404) | Require authentication for the workspace. Offer session recovery on expiry. Remove protected details on loss of access and provide a route back to an authorized screen. Keep object names and private content out of access errors. |
| Offline, timeout, throttled (429), dependency failure (503) | Keep unsent changes in the open form. Show a retry and honor the server’s retry interval. After an ambiguous save or create, reconcile the submitted change with the server using its revision or stable operation identity. Retrying an add must produce one character or step. |

Enforce educator scope at the service for every path, character, draft, publication and attempt. Learner-visible exam briefs, captions and call details must exclude criteria, expected actions, coaching and criterion-bearing metadata until completion. Use the server’s learner-safe projection directly. Keep private drafts, transcripts, prompts and permanent credentials out of browser persistence, telemetry, URLs and routine logs. Use authenticated, non-cacheable responses for private data. [Access conventions](../docs/access.md)

### Evidence after a learner call

Provide an authorized drill-down from a selected publication and step to its recorded attempts and detail. An attempt opens read-only with its patient, immutable assignment, rubric version, attempt ID and evaluated transcript revision. The educator and learner must resolve the same delivered exchange by stable turn ID. Present call outcome, transcript completeness and review readiness independently. For pending, partial, corrected or unavailable feedback, show what is known. On a revision change, refresh the review and transcript together before highlighting a quote. A review retry reprocesses the same attempt.

Open **Attempt evidence** for a step and select a publication. Show original practice and exam calls and their server-calculated scores and assessable denominators. A new publication can have zero attempts while an older one still has evidence. Report an unassessable objective separately from a missed opportunity. [Studio evidence API](../docs/studio-contracts.md) · [Progress and evidence rules](BACKEND_SPEC.md#6-progress-replay-and-studio)

For example, an exam author can define three criteria for inviting the concern, acknowledging it and checking understanding of the next step. The learner sees a neutral task before the call. After completion, two demonstrated actions and one partly demonstrated action yield 2½ of 3 assessable points (83%). If the transcript ends before there is evidence of an opportunity for the third action, the service excludes that criterion from the denominator. If none can be assessed, show the reason and withhold the rating. [Final exam](APP_SPEC.md#final-exam)

## Desktop presentation and accessibility

- Use the available workspace width for the toolbar, catalogue, builder and character grid with consistent side gutters. Give the sidebar a distinct surface and a divider that follows its position at narrower widths.
- Keep the dark palette as the default. Offer a persistent appearance switch with moon and sun options in the sidebar and on the sign-in screen. Use readable text, a visible selected theme and clear keyboard focus in both palettes.
- Animate workspace and step changes, menus, sheets and dialogs with short transitions. Honor the browser’s reduced-motion preference and keep keyboard focus attached to the active view.
- On reload, show the wordmark, spinner and loading label directly on a white layer covering the viewport. Fade the layer when credential restoration finishes. During route changes, keep the sidebar mounted and show gray placeholders shaped like the destination content. With reduced motion, show static placeholders and dismiss the startup layer immediately.

Use page 06 at its 1440 px reference width for visual comparison. The shell uses dark navy surfaces, rounded raised panels, Google Sans, muted blue primary actions and restrained mint state cues. Use the page’s shadcn primary, outline and ghost button patterns. Preserve sponsor and product naming. The editing sheet is about 682 px wide at reference size. **Publish this course?** is a compact centered confirmation. [Desktop reference](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=113-4)

- At narrower widths or larger text, move navigation above the workspace, wrap chips and cards, and let the list and inspector stack. Keep title, assignment, selected state, errors and actions reachable. Sheets may use the available width and scroll their content. Verify at 200% browser zoom with long titles and names.
- Support keyboard operation of navigation, the account menu, path and step rows, move buttons, portrait and difficulty choices, sheets and dialogs. Give icon-only controls contextual names such as **Edit Mara Weber**. Expose selected, expanded, busy and disabled states. Preserve a visible focus indicator and adequate text contrast.
- Move focus into the opened sheet or dialog, contain it while modal and restore it to the opener or saved row on close. Escape follows the cancel/dismiss path and protects dirty edits. Announce saves, move results and field errors to assistive technology. Use text or an accessible state for every badge and check. Respect reduced motion.

## Expected educator journeys

| Check | Passing observation |
|---|---|
| Enter and switch courses | Open the current course, a lesson and a step. Check that the builder breadcrumb shows only the catalogue and course. Follow **Courses** back to the catalogue. Open another authorized course, switch to **Characters**, reload and select **Courses** in the sidebar. Verify the remembered course and level. Cover no assigned courses, expired access and deleted selections separately. |
| Add or edit a character | Create a character, save, reopen and assign it to a practice step. Check the selected name, voice, attitude and inherited difficulty. Cancel another edit. No change appears in the picker. A missing portrait has an accessible fallback. |
| Compare voice samples | Play two voices in succession and check that the second replaces the first while the selected voice stays the same. Stop a sample with the keyboard, close the sheet during playback, and retry a failed sample. |
| Read the lesson hierarchy | In both themes, check the separator between lessons, the indented steps and the selected row marker. Each drag handle belongs visibly to its lesson header or practice row, and the insertion line follows that level’s alignment. The exam has no drag handle. |
| Author and reorder | Add a practice step, enter objectives and override difficulty. Drag a lesson and move a practice step within its lesson and into another lesson. Repeat with keyboard handles, cancel a drag and check a failed save. Reload to verify the accepted order and selected step. The exam stays last. |
| Validate two different practice steps | Author Mara’s routine case and Leyla’s explanation task with distinct observable criteria. Reassign a character, inspect inherited difficulty, set an override and resolve an identity conflict. Verify the brief, role content and rubric for each saved assignment. |
| Confirm or cancel | Open **Publish course** from a saved course, check its revision and cancel. Verify the saved selection and previous live version. Return to **Courses** and check that **Add course** opens the creation form. |
| Publish under contention | Reject an incomplete assignment, a dangling objective reference and a concurrent character edit with a recoverable issue. In two browser sessions exercise a stale save. Lose the success response to a publish and retry. One immutable version exists for the confirmed revision. |
| Follow one real attempt | Publish Mara, read the learner brief, start a call, change the assignment and republish while connected. End the call, open its debrief and the same attempt from Studio. Compare publication, step, case, character, rubric, attempt and transcript revision. A fresh brief uses the new assignment. |
| Verify exam boundaries and evidence recovery | Inspect learner-facing exam responses before and during a call. Criteria first appear in the completed exam review. Check a partial transcript, a late correction and an unavailable review. The educator sees the current cited turns and assessable denominator. Verify empty publication counts and confirm that replay leaves original attempt counts unchanged. |
| Verify access and accessibility | Exercise a learner session, another educator’s out-of-scope object and an expired session. Complete selection, character editing, step and exam editing, reordering and publication with keyboard only and at larger text. Check focus recovery, field labels, live announcements and reduced motion. |
| Verify layout and theme | At desktop width, the right gutter beside the workspace matches the left. At narrow width, the navigation and content fit without horizontal scrolling. Switch to light theme, open a menu and editor, and reload. Verify the saved theme, readable labels and focus rings in both palettes. |
| Verify loading states | Delay session restoration and confirm that the white layer covers the viewport before fading. Delay a route read and check its content-shaped placeholders with the sidebar still mounted. Repeat with reduced motion. |

Use the published Mara encounter and its traceable debrief for the primary live check. Verify a second authored practice case and the final exam against their own rubrics. [Application acceptance checks](APP_SPEC.md#acceptance-checks)
