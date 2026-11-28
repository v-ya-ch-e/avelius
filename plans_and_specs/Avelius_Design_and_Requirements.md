# Avelius

## Product requirements and design specification

**Version 1.0 · 28 November 2026 · Design handoff for Figma**

Avelius lets medical students practise a realistic conversation with a simulated patient, then understand the important moments in that conversation. Educators define the case, the patient and the rules for disclosure in a compact web workspace.

This document combines the product decisions, user flows, screen specifications, design system and implementation requirements. It specifies the first working version and reserves a clearly separate design for later conversation replay. It is a design specification, not a claim that a voice integration or clinical assessment has already been validated.

**Design direction:** dark throughout; SF Pro on the iOS app; Google Sans on the web; large mobile controls; shadcn as the web component foundation; navy, mint and blue drawn from Avelios's visual language. The product name is **Avelius**. [S01, S02]

---

## 01 · The product we are building

### The student's job

"Let me practise a patient conversation, stay immersed while speaking, and understand what I could do better afterward."

The first version has three mobile screens: **Practice, Conversation and Debrief**. A student opens the published encounter, reads the brief, starts a call, speaks freely, ends it and reviews evidence from that attempt. The student does not navigate provider settings, reasoning traces or a course administration system.

### The educator's job

"Let me define a believable patient, control what they know and reveal, try the encounter, and inspect what students actually did."

The web experience is one **Case Studio** workspace with three tabs: **Case, Patient and Attempts**. There is one seeded case and two patient behavior presets. The instructor chooses the active preset, edits it and publishes an encounter. A course title can appear as context; a course builder is outside the foundation.

### What a successful foundation proves

An instructor can publish an authored case. The mobile app starts that exact version. The patient responds consistently, expresses a recognizable personality and handles interruption. Ending the call produces a useful transcript, key moments and specific feedback. The same attempt appears in the instructor workspace.

The official Avelios brief prioritizes naturalness, medical consistency, personality and a working live conversation. It encourages a polished focus. These criteria support concentrating on the encounter and its review. [S01]

### Decisions already made

| Decision | Specification |
|---|---|
| Name | Avelius; use an original text wordmark for the prototype. |
| Theme | Dark on mobile and web; no theme switch in the foundation. |
| Mobile | iOS-first design; SF Pro and prominent, comfortably separated controls. |
| Web | Google Sans and restyled shadcn components. |
| Conversation | Open microphone conversation; either participant may speak naturally. |
| Normal call UI | No Listening, Thinking, Processing or Patient speaking labels. |
| Voice provider | Try ElevenLabs first; evaluate actual conversation behavior before committing. |
| Disclosure | Semantic rules over fixed case facts; several valid questioning paths. |
| Core review | Summary, objective evidence, key moments and full available transcript. |
| Later replay | Select a key moment after the call, return to that context and continue as a new branch. |
| Delivery sequence | Working encounter and review first; additional teaching features afterward. |

---

## 02 · Scope and boundaries

### Foundation: implement and design completely

| Capability | What must work |
|---|---|
| Encounter brief | Show the published patient, task, duration estimate and learning focus. |
| Voice conversation | Start, speak, interrupt, mute, display optional captions and end cleanly. |
| Patient behavior | Preserve case truth while allowing hesitation, digression, repetition and appropriate interjection. |
| Case authoring | Edit a seeded case, clinical facts, disclosure rules and observable learning objectives. |
| Patient authoring | Select portrait, voice and behavior preset; preview the result. |
| Publication | Save a draft and publish an immutable version used by new attempts. |
| Debrief | Show available transcript, evidence-based feedback and a chronological key-moment overview. |
| Moment inspection | Open the relevant transcript context from a moment card. |
| Attempts | Inspect real sessions and a few correctly defined aggregate counts. |
| Recovery | Handle denied microphone access, lost connection, partial transcript and failed feedback without losing available work. |

### Later: design the entry point, then implement after the foundation

Conversation branching from key moments; comparison of original and new attempts; broader course progression; additional clinical cases; richer cohort reporting; recorded-audio playback; complex family or child encounters; expressive symptom sounds that have not been validated.

Do not show a working-looking replay button in the foundation. Place the future variant on a separate Figma page. The underlying IDs and case-version references should support adding it later without changing the main navigation.

### Deliberate limits

No signup flow, role-management system, public case marketplace, leaderboard, streak economy, diagnosis recommender, animated talking head or hospital integration is required. Use a controlled demo entry for the learner and a team-restricted instructor workspace. A public deployment must not expose editing controls or permanent provider credentials.

No claim of validated educational outcomes or clinical scoring is part of this prototype. The first assessment evaluates specific communication behaviors against an authored rubric.

---

## 03 · The case and conversation model

### Keep these concepts separate

| Object | Meaning |
|---|---|
| Lesson | The student's task and two or three observable learning objectives. |
| Case | What is medically and contextually true. |
| Patient profile | Identity, voice, behavior and permitted knowledge or recall. |
| Disclosure rule | When and how an authored fact may enter the conversation. |
| Published version | A frozen bundle of lesson, case, selected profile and rubric. |
| Attempt | One conversation pinned to a published version. |
| Key moment | A meaningful exchange linked to actual transcript turns. |
| Debrief | Feedback derived from the attempt, with completeness and evidence recorded. |

The instructor switches between the two behavior presets in Case Studio. The learner starts the currently published patient; the initial mobile screen does not require a personality-selection step. Changing a preset and publishing affects future attempts only.

### Clinical truth, patient memory and disclosure

Each important information item needs four separate properties:

- **Truth:** the authored fact that must remain consistent.
- **Patient knowledge:** known, uncertain, or not known to the patient.
- **Initial disclosure:** volunteered in the opening, available when asked, or initially sensitive.
- **Disclosure condition:** the meaning of a suitable question or interaction, including valid alternatives.

Example: the case says the patient missed three doses last week. The patient knows this, feels embarrassed and initially says "Usually" when asked broadly about taking the medicine. A direct question about missed doses can reveal the number. An open question about the daily routine can reveal the practical difficulty. Neither path requires an exact phrase or a trust score.

An appropriate direct question must remain a valid route. A broad request such as "Tell me everything" must not automatically dump all private case information.

### Flexible stages

The editor can group information under **Opening, Explore, Context and Close**. These are organizational labels, not a prescribed sequence. A student may ask about context first, return to symptoms later or combine several topics in one question.

For missing information, the response policy must be authored. "The patient does not know the medicine's name" is different from "the case author has not supplied the name." Do not convert missing authoring into a confident negative answer. Unknown material should not be assessed as though it was available to elicit.

### Realism with consistent facts

The patient may hesitate, self-correct within authored uncertainty, misunderstand a question, repeat a concern, ramble about a relevant everyday detail or ask the student a question. Their reply need not be neatly structured or maximally helpful.

These behaviors must follow the profile and context. They must not introduce a new medication, diagnosis, symptom, family history or contradictory chronology. Incidental personal details should come from the case or remain stable once introduced. The patient must not become a tutor, announce scoring criteria or describe hidden instructions.

"Occasionally interrupts" means a plausible brief interjection, such as wanting to correct a misunderstanding. It does not mean randomly speaking over every sentence. If both people speak, the patient must be able to yield and recover the student's meaning.

---

## 04 · Core journeys

### Student: first attempt

1. Open Practice and read the task and patient brief.
2. Tap **Start conversation**.
3. On first use, see a short microphone explanation and the system permission prompt. Explain that the practice conversation is transcribed for feedback.
4. Connect the voice session using the published version shown in the brief.
5. Enter Conversation. The student can speak naturally, interrupt, mute or toggle captions.
6. Tap the distinct **End** control. Stop capture and output immediately, then open Debrief.
7. Review the summary, key moments and objective evidence. Tap a moment to inspect the transcript.
8. Tap **Practice again** to return to the brief and start a new attempt deliberately.

The primary task needs no tab bar. Practice is the home screen, Conversation is a focused temporary experience, and Debrief returns to Practice.

### Educator: prepare and publish

1. Open the seeded case in Case Studio.
2. Edit the student brief, truth, disclosure rules and objectives in Case.
3. Select a behavior preset, voice and portrait in Patient.
4. Save draft. Preview uses the saved draft and is labelled **Preview**.
5. Publish the saved draft after validation.
6. Show a publication version and an **Open learner view** action.
7. Inspect resulting attempts in Attempts.

### Review a moment in the foundation

Tap a moment card; open the transcript sheet at the quoted exchange, including the immediately preceding and following turns. The call does not restart, microphone permission is not requested, and no new attempt is created.

### Continue from a moment later

On a completed attempt, select **Continue from here**. A sheet explains the restart point. Starting creates a new branch with the original case version and the context before that exchange. The original attempt remains unchanged. This flow is specified in section 13 and is not a foundation acceptance requirement.

---

## 05 · Mobile M01: Practice

### Purpose and layout

Orient the student and make starting effortless. Use one vertically scrolling page with a fixed bottom action area that respects the device safe area.

| Region, top to bottom | Content and behavior |
|---|---|
| Header | Avelius wordmark; no profile icon or empty menu. |
| Page title | "Your next conversation"; one short explanatory sentence. |
| Lesson context | Course label and lesson title, visually secondary to the encounter. |
| Patient block | Portrait, name, age and a short patient-facing situation. |
| Practice focus | Two or three concise learning objectives, expressed without revealing hidden facts. |
| Practical detail | Approximate duration and an indication that this is a simulated patient. |
| Previous attempt | After a completed attempt, a compact "Last attempt" row opens its Debrief. Omit before the first attempt. |
| Bottom action | Full-width mint **Start conversation**, with a prominent phone or conversation icon. |

**Suggested copy:** "Practise a follow-up conversation. Explore the patient's experience, clarify uncertainty and check that you understood them."

Do not expose the private concern, sensitive disclosure rules or expected answer in this screen. A learning objective can say "Explore the patient's routine" without saying "Discover the three missed doses."

### Pre-call sheet

Title: **Before you begin**. Explain microphone access and transcription in two short sentences. Provide **Allow microphone** and **Not now**. A first-use note recommends a quiet spot or headphones without blocking the user.

After permission, the start button may show **Joining...** before the call begins. This is a connection step outside the ordinary conversation. If connection fails, remain on Practice with **Try again**; do not create a usable-looking empty encounter.

### Required states

| State | Visible response |
|---|---|
| Loading | A small skeleton in the encounter area; no fictitious patient. |
| No published case | "Your practice will appear here when it is ready." No enabled Start button. |
| Load failed | "Couldn't load this encounter." **Try again**. |
| Microphone denied | Explain where permission can be enabled; offer **Open settings** where supported and **Try again**. |
| Version changed before start | Refresh the brief and ask the student to start from the updated brief; never silently change the case during connection. |
| Returning student | Preserve access to the latest attempt without adding an entire history screen. |

---

## 06 · Mobile M02: Conversation

### The central experience

The screen should feel like being in a call with a person. Ordinary turn-taking is conveyed by the conversation itself. There are no visible Listening, Speaking, Thinking or Processing badges, progress dots, model names, tool notices or response timers.

### Layout

| Region | Specification |
|---|---|
| Top | Patient name and a small elapsed-time counter; portrait can be incorporated into the identity block. |
| Center | A restrained circular voice element, approximately 180-220 pt, with substantial space around it. |
| Caption region | Optional recent spoken text, below the voice element and above controls; reserve space so toggling captions does not move the main controls. |
| Controls | Captions, Microphone and End, each with a visible short label and a large tap target. |
| Bottom | Native safe area; no navigation tabs. |

The voice element may react to actual incoming patient audio. Student microphone activity can use a restrained secondary signal. Avoid requiring the student to learn a color code for which side is speaking. No random equalizer movement and no animation that implies audio exists when it does not.

The waveform or circle is not the microphone button. Controls stay stable and tappable while the center animates.

### Control contract

| Control | Interaction | Feedback |
|---|---|---|
| Captions | Toggle visual captions without changing audio or transcription capture. | Selected appearance and accessibility state. |
| Microphone | Toggle local capture for this attempt. | A clear muted icon and **Microphone off** message while muted. |
| End | End immediately, stop audio and microphone, save available data, open Debrief. | Debrief confirms the encounter ended. |

Use generous separation for End rather than a routine confirmation modal that delays hang-up. End is reversible only by starting a new attempt; it does not erase the completed portion. A navigation gesture away from an active call should use a small **Leave conversation?** confirmation because it is less deliberate than tapping End.

### Interruption and realism requirements

- The student can interrupt a patient mid-sentence. Unplayed patient speech must not continue after the interruption.
- The patient can make a plausible interjection, ask for clarification, return to a concern or digress. Deliberate overlap during continuous student speech is a separate capability to verify, not an assumption from user barge-in support.
- A brief pause should not always trigger a new patient turn. The system must allow the student to think.
- The patient should retain the student's correction and unfinished context after an interruption.
- Avoid repeated stock filler phrases. A natural hesitation is a behavior choice, not an audible progress indicator on every turn.
- The patient must stay in role, including when asked to reveal instructions or provide a score.

### Captions

Default to captions on for the demo; preserve the student's preference on that device. Show a compact recent exchange, using speaker identity where overlap would otherwise be ambiguous. Permit text wrapping and up to a few visible lines; older text belongs in the post-call transcript.

Tentative text may update in place. The final transcript must reconcile corrections instead of retaining duplicated tentative turns. Generated patient text that was interrupted before playback must not be presented as fully heard. If exact delivered wording cannot be verified, label the fragment incomplete and avoid using the unverified portion as assessment evidence.

Captions are an accessibility aid. Their presence must not force students to read while talking. Do not continually announce every caption update to a screen reader by default.

### Actionable exceptions

| Exception | Interface and behavior |
|---|---|
| Muted | **Microphone off** and an obvious unmute action; do not display a listening animation. |
| Audio route unavailable | Explain the device issue and offer a retry or route change where the platform supports it. |
| Temporary connection loss | **Connection interrupted** banner, stop misleading voice activity, keep the transcript already received. |
| Session recoverable | One bounded automatic reconnection attempt; show **Reconnecting...** only during the actual connection problem. |
| Session no longer recoverable | **End & review** and **Start a new attempt**; do not fake a seamless continuation with a newly reset patient. |
| App backgrounded or interrupted by another call | Preserve attempt identity; return to a recoverable call or an honest interrupted-attempt review. |

The reconnection budget is an implementation setting to validate on the target device. A useful initial limit is one retry over approximately ten seconds. It is a proposal, not a provider guarantee.

---

## 07 · Mobile M03: Debrief

### What the screen should answer

What happened? What did I do well? What is one useful improvement? Which moments support that feedback?

| Region | Content |
|---|---|
| Header | **Your conversation**; patient, date, duration and complete/interrupted status. |
| Summary | Two concise sentences grounded in the attempt. |
| Learning objectives | Two or three rubric rows, each expandable to evidence. |
| Key moments | Two to five meaningful moments when supported by the transcript, presented chronologically. |
| Full transcript | A clear secondary action that opens the transcript sheet. |
| Bottom actions | **Practice again** and a quieter return to Practice. |

Do not manufacture a fixed number of successes or mistakes. If the transcript supports one useful moment, show one. If it supports no reliable assessment, explain that plainly.

### Key-moment card

Each card contains a timestamp, short title, type, exact excerpt and one explanation. The whole card may open the transcript context; the visible action is **View exchange**.

Example design copy:

> **01:14 · Opportunity to explore**
>
> **Clarify an uncertain answer**
>
> Patient: "Usually."
>
> The conversation moved on without clarifying what that meant. A follow-up about the patient's routine could have made the account more specific.
>
> **View exchange**

This is illustrative copy. Production cards must come from the actual transcript and cannot claim a later disclosure would certainly have occurred.

A moment may mark a useful question, clarification, patient disclosure, interruption or missed follow-up. Its title should describe the interaction, not a speculative judgment about the student's personality.

### Objective evidence

Use **Demonstrated**, **Partly demonstrated**, **Not observed**, and **Cannot assess**. "Not observed" means the behavior is absent from the assessable transcript; it must not imply the patient never experienced it when evidence is missing. Explain why an objective is unassessable when the transcript is partial.

Do not score accent, fluency, inferred emotion or a student's personal traits. No overall empathy percentage, diagnosis score or confidence-looking number without an explicit, justified scoring method.

### Transcript sheet

Open as a full-height sheet on mobile with a sticky title and close action. Show speaker, time and final text. When opened from a moment, scroll to and highlight the linked turns, with neighboring context visible. The transcript is readable and selectable. No audio play button appears unless an actual recording exists and playback is implemented.

### Completion and failure states

| State | What remains available |
|---|---|
| Preparing review | The call is visibly ended; duration and available transcript appear immediately. Show **Preparing your review** only in this post-call screen. |
| Final transcript pending | Preserve provisional text with a small accuracy/completeness note; do not publish final judgments prematurely. |
| Feedback ready | Replace the pending section with evidence and moments, without changing scroll position unexpectedly. |
| Partial transcript | **Review based on the available conversation**; restrict assessment to usable evidence. |
| Feedback failed | Keep transcript and attempt. **Retry review** reruns analysis, not the call. |
| No usable transcript | Explain why feedback is unavailable. Offer **Practice again**; do not invent a summary. |

A provider's final post-call data can arrive after disconnection. The application must handle that delay rather than treating hang-up as completed analysis. [S05]

---

## 08 · Web W01: Case Studio

### One workspace, three tabs

Use a full-width top header and **Case / Patient / Attempts** tabs. A permanent sidebar is unnecessary for these destinations. The header contains the case title, draft/publication status, **Save draft**, **Preview**, and **Publish**. **Open learner view** is available once a version exists.

At 1440 px, use a centered workspace up to 1360 px with 32 px outer padding. Case and Patient use an editor column and a narrower summary/preview column. At 1280 px, preserve useful form width. Below roughly 1100 px, move preview to a drawer rather than compressing both columns. Small-screen instructor authoring is a later optimization; the learner experience remains the mobile priority.

### Case tab

Arrange content as clear stacked sections separated by spacing and rules. Avoid enclosing every field in another card.

| Section | Fields and controls |
|---|---|
| Lesson | Title, student task, approximate duration and optional course label. |
| Student brief | What the student knows before the call; editable independently from hidden facts. |
| Case facts | Label, factual value, patient knowledge, optional note about uncertainty. |
| Disclosure | Information cards referencing facts; opening/when asked/sensitive mode and semantic conditions. |
| Learning objectives | Two or three objectives, evidence descriptions and permitted partial success. |

Add facts and disclosure cards inline or in a small dialog. Reordering changes author organization only, unless a stage label is explicitly changed. Deleting a fact referenced by a disclosure rule or objective must identify the dependency rather than leaving a broken reference.

The secondary column shows a **Student brief preview** and a compact **Case check**. It reports missing fields or contradictory configuration in plain terms. It does not pretend to medically validate the case automatically.

### Disclosure card editor

| Field | Interaction |
|---|---|
| Fact | Select an existing fact; display its value read-only here. |
| Patient knowledge | Read-only reference to the fact's Known / Uncertain / Not known value and authored wording; Edit fact opens its single source. |
| Disclosure | Opening / When asked / Sensitive. |
| Initial response | Optional patient wording or description, such as a brief minimizing answer. |
| Suitable approaches | Short descriptions of valid semantic routes; allow several. |
| Boundaries | What must not be added or assumed. |
| Learning objective | Optional link to the objective that this information helps assess. |

Store patient knowledge once on the fact's patient-view properties; disclosure rules reference that value and must not maintain a conflicting copy. Validate the opening utterance against the selected profile's permitted initial disclosures.

Use text fields and simple selectors. Do not require a node graph, scripting language, exact phrase matcher or a numerical trust slider.

### Patient tab

| Section | Fields and controls |
|---|---|
| Identity | Name, age, portrait selected from a small asset set. |
| Voice | Available voice options with a short **Listen** sample; selected language. |
| Behavior preset | Reserved / Talkative as two starting points, both editable. |
| Conversation style | Concise behavior description covering hesitations, digressions, concerns and interjections. |
| Opening | The first patient utterance, consistent with the initial disclosure rules. |
| Private concern | Authored concern and the reason for reluctance. |

Keep the active preset obvious. Switching a preset with unsaved changes offers **Keep editing** or **Apply preset** and does not silently discard work. This modifies the draft only.

The instructor controls patient behavior, not a provider console. Provider model IDs, latency charts, tool traces and detailed turn-taking parameters belong in an internal diagnostic view, not the primary authoring flow.

### Preview drawer

Preview starts from the saved draft and is labelled **Preview of draft**. Use the same voice controls and caption behavior as the learner. A separate instructor-only disclosure list can show what was permitted and what was actually spoken. Its events support debugging the case; they are not visible in the learner call.

End preview cleanly. Preview attempts are stored separately or tagged and excluded from student analytics. If the draft has changed since the preview, say so in Case Studio; do not imply the preview covered the latest edits.

---

## 09 · Publication, attempts and analytics

### Save and publish behavior

Use explicit saving in the foundation. Editing displays **Unsaved changes**. **Save draft** persists the editable state and returns **Saved**. Save failures preserve the local edits and offer **Retry save**.

**Publish** applies only to a saved draft. If there are unsaved changes, offer **Save and publish** or **Keep editing**. Validate required identity, opening, facts, disclosure references and learning objectives before publication. Name missing fields next to the fields and summarize them near the action.

The confirmation should say: **Publish this version for new practices? Existing attempts will keep their original version.** After publication show the version and time. Subsequent editing creates a new draft while the published version remains usable.

Switching Studio tabs preserves edits. Leaving the workspace with unsaved changes prompts **Save draft**, **Discard changes**, or **Keep editing**. A stale draft revision must block silent overwrite, preserve local edits and offer copying those edits or reloading the saved draft. A merge/comparison interface is outside the foundation.

### Attempts tab

Use a list or simple table and an attempt-detail drawer. Columns: time, patient preset, case version, duration, outcome and review availability. Selecting a row opens the summary, key moments, objective evidence and transcript from that attempt.

Keep these dimensions independent:

- **Call outcome:** ended by student, interrupted, or failed to start.
- **Transcript:** complete, partial, or unavailable.
- **Review:** preparing, available, or failed.

An interrupted call can still have useful feedback. A normally ended call may have incomplete transcription. A technical failure must not be described as poor student performance.

### Minimal analytics

Show three factual summary items: attempt count, completed/interrupted breakdown, and objective evidence coverage. Include the selected case version and exclude previews from the default denominator.

If aggregating an objective, use a statement such as **Demonstrated in 3 of 5 assessable attempts**. Separately count unassessable attempts. Do not label anonymous attempts as unique students or compare different rubric versions as if they were identical. Do not show an improvement rate until paired original/retry data exists.

The empty state is **No attempts yet**, with **Open learner view** when the case is published. Analytics load failures leave the case editor usable. Sample data, if used for Figma, must be labelled **Sample data**.

---

## 10 · Avelius design system

### Visual character

Dark navy provides the continuous background. Slightly lighter surfaces define depth. Mint identifies the principal action; blue supports the brand. White and cool gray carry the text. Use generous space and oversized call controls without turning the instructor editor into an oversized dashboard.

Use an Avelius text wordmark. Sponsor styling is a reference; do not reuse a system icon as the product logo. Portraits should be credible and consistently cropped. The first design can use a small licensed or purpose-created asset set; a talking-head animation is not required.

### Semantic color variables

These are proposed product tokens. The navy, mint and brand-blue values are grounded in Avelios's published website styles; the supporting surfaces and text values are designed for this product. [S02]

| Figma variable | Value | Role / web mapping |
|---|---|---|
| color/bg/canvas | #001233 | Main background; --background |
| color/bg/surface | #07142B | Resting sections and cards; --card |
| color/bg/elevated | #0D2141 | Sheets, menus and controls; --popover, --secondary |
| color/bg/hover | #163055 | Hover and selected surfaces; --accent |
| color/text/primary | #F5F8FF | Main text and icons; --foreground |
| color/text/secondary | #B8C6DC | Descriptions and supporting content |
| color/text/muted | #8FA3BF | Metadata; --muted-foreground |
| color/action/primary | #00F8C2 | Main CTA; --primary |
| color/action/on-primary | #001233 | Text/icons on mint; --primary-foreground |
| color/brand/blue | #0058DC | Supporting filled brand surfaces |
| color/text/link | #8AB4FF | Text links and information emphasis |
| color/border/subtle | #243B5A | Decorative separation; --border |
| color/border/control | #647995 | Necessary input boundaries; --input |
| color/focus/ring | #00F8C2 | Keyboard focus; --ring |
| color/status/danger | #FF9AA8 | Errors and destructive emphasis |
| color/status/warning | #FFD18A | Cautions |
| color/action/end | #B4233F | End-call filled control; white foreground |

Use status text and icons alongside color. No routine conversational state badge is introduced by the token system. Destructive buttons and errors have distinct text roles even when they share a hue family.

### Contrast and accessibility

Calculated opaque color pairs: primary text on surface is approximately 17.27:1; muted text on elevated is 6.22:1; navy on mint is 13.41:1; white on brand blue is 6.12:1. Brand blue on navy is only about 3.02:1, so use the lighter link token for small text. The subtle border is decorative; necessary control outlines use the stronger border token.

Target at least 4.5:1 for normal text and 3:1 for required non-text control/state information. These pair calculations do not validate every final screen; opacity, selected states and actual adjacent surfaces must be checked in Figma. [S12, S13]

### Typography

SF Pro is the mobile design font. Implement native iOS typography through system font APIs and semantic text styles rather than distributing extracted Apple font files as webfonts. Google Sans is the web design font and is available under SIL OFL 1.1; preserve its license with distributed assets. Figma documents availability of Google and Apple fonts in files. [S08, S09, S10]

| Role | Mobile: SF Pro, pt / line height | Web: Google Sans, px / line height |
|---|---|---|
| Page title | 34 / 41, bold | 32 / 40, bold |
| Section title | 22 / 28, semibold | 24 / 32, semibold |
| Patient / card title | 20 / 26, semibold | 20 / 28, semibold |
| Body | 17 / 24, regular | 16 / 24, regular |
| Emphasized body | 17 / 24, semibold | 16 / 24, medium |
| Main button | 17 / 22, semibold | 14 / 20, semibold |
| Metadata / caption | 13 / 18, medium | 13 / 18, regular |

Body copy must wrap. Use auto-height text frames. Support larger accessibility text on mobile; let sections grow rather than truncating the task, feedback or transcript. Timers use tabular numerals where available. Default copy is English for the prototype; case language is an explicit field so German can be tested without mixing languages accidentally.

### Icons, controls and spacing

| Element | Specification |
|---|---|
| Mobile primary call controls | 32-36 pt glyph inside a 72-80 pt target, plus a visible label. |
| Mobile secondary controls | 24-28 pt glyph inside a 48-56 pt target. |
| Mobile navigation | 20-24 pt glyph; minimum 44 pt target. |
| Patient identity | 64-80 pt portrait where appropriate; larger central voice element in the call. |
| Desktop controls | 44-48 px principal control height; 20-24 px icons. |
| Spacing | 4, 8, 12, 16, 20, 24, 32, 40, 48 and 64. |
| Mobile page margin | 24 pt on the primary frame; reduce to 20 pt on compact frames. |
| Radius | 8 small; 12 inputs/buttons; 20 cards; 28 sheets; fully rounded call controls. |

Use SF Symbols for native iOS UI controls and Lucide for web equivalents. Use actual library assets rather than emoji. Keep icon meanings consistent: microphone, captions and end-call phone. Check symbol availability for the intended iOS version. [S16]

The request for large icons applies most strongly to the call and starting an encounter. It should not force every metadata row or editor field to compete visually with the primary task.

### Motion and focus

Use brief, restrained transitions, generally around 150-220 ms for controls and 220-300 ms for sheets. The voice visualization follows real audio and returns to rest without declaring a turn state. Under reduced motion, use a stationary visual with small non-motion changes if needed. Do not pulse the whole screen or replace readable control states with animation.

On web, keep a visible focus ring, correct tab order, keyboard-operable controls and dialog focus restoration. On mobile, expose accessible labels and selected/muted states. Captions, screen-reader access and larger text must remain usable with the dark theme.

### shadcn implementation mapping

Use CSS-variable theming and semantic surface/foreground pairs. Map the tokens above consistently, set the app to dark and map the sans font to Google Sans. shadcn's theming guidance explicitly supports this approach. [S11]

| Product need | shadcn foundation |
|---|---|
| Main actions and toggles | Button, Toggle, Switch |
| Workspace tabs | Tabs |
| Case and patient fields | Field/Form, Input, Textarea, Select, Radio Group |
| Fact / disclosure editor | Dialog or Sheet with the same form controls |
| Publish and unsaved changes | AlertDialog |
| Preview and attempt detail | Sheet, Scroll Area |
| Attempts | Table, Badge, Dropdown Menu |
| Objective evidence | Accordion or Collapsible |
| Loading and messages | Skeleton, Alert, Toast for noncritical confirmation |

Avoid showing toast messages for problems the user must fix; persistent inline errors belong next to the relevant field or section. Preserve working component semantics while changing typography, color, spacing and radius.

---

## 11 · Figma file structure and frame checklist

### Pages

| Page | Contents |
|---|---|
| 00 · Read me | Product promise, scope, decisions and core prototype links. |
| 01 · Foundations | Dark color variables, typography, spacing, icons, motion notes. |
| 02 · Components | Mobile controls, cards, moment/evidence components and web primitives. |
| 03 · Mobile core | Practice, Conversation and Debrief with required variants. |
| 04 · Case Studio | Case, Patient and Attempts plus overlays and publication states. |
| 05 · Later replay | Clearly marked future branch flow, excluded from the foundation prototype. |

### Frame sizes

Primary mobile: **430 × 932**. Compact verification: **390 × 844**. Use native safe-area guides rather than treating the whole frame as available content. Primary desktop: **1440 × 1024**. Compact desktop: **1280 × 900**. These are design/test viewports, not fixed runtime dimensions.

Use Auto Layout for content, fill/hug constraints appropriately, and real component variants. Make the call controls stay reachable on the compact frame and with larger text. Desktop form labels should not collapse into narrow two-column fragments.

### Mobile frames

| ID | Frame | Required content |
|---|---|---|
| M01-A | Practice / Ready | Published encounter, task, patient and Start. |
| M01-B | Practice / Returning | Ready state plus latest-attempt row. |
| M01-C | Practice / Unavailable | No case versus failed load as distinct variants. |
| MO01 | Microphone / Preflight | Explanation, permission action and denied variant. |
| M02-A | Conversation / Connected | Patient, voice element, captions and controls; no turn-state labels. |
| M02-B | Conversation / Captions off | Same layout and control positions. |
| M02-C | Conversation / Muted | Actual muted control and actionable message. |
| M02-D | Conversation / Connection issue | Reconnecting and unrecoverable variants. |
| M03-A | Debrief / Ready | Summary, objectives, real key moments, transcript and new-practice action. |
| M03-B | Debrief / Preparing | Ended-session shell and usable available transcript. |
| M03-C | Debrief / Partial | Limited evidence and explicit completeness note. |
| M03-D | Debrief / Review failed | Transcript preserved, Retry review. |
| M03-E | Debrief / No transcript | Honest empty review with next action. |
| MO02 | Transcript / Moment selected | Anchored exchange with surrounding context. |
| MO03 | Leave conversation | Small confirmation for unintended navigation away. |

These are variants and overlays of three destinations, not fifteen navigation screens.

### Desktop frames

| ID | Frame | Required content |
|---|---|---|
| W01-A | Studio / Case | Brief, facts, disclosure and objectives. |
| W01-B | Studio / Patient | Identity, voice, behavior preset, opening and concern. |
| W01-C | Studio / Attempts | Real counts, attempt list and selection behavior. |
| W01-D | Studio / Attempts empty | Empty state and learner-view action. |
| WO01 | Fact / Disclosure editor | Fields and reference validation. |
| WO02 | Preview | Draft voice test and instructor-only disclosure inspection. |
| WO03 | Attempt detail | Key moments, objective evidence and transcript. |
| WO04 | Publish | Confirmation, blocked validation and success states. |
| WO05 | Unsaved / Save conflict | Save, discard, keep editing and conflict recovery. |

### Component set

Create `Mobile/EncounterCard`, `Mobile/CallControl`, `Mobile/VoiceStage`, `Mobile/Caption`, `Shared/PatientIdentity`, `Shared/KeyMoment`, `Shared/ObjectiveEvidence`, `Shared/TranscriptTurn`, `Web/DisclosureCard`, `Web/PublicationStatus` and `Web/AttemptRow`.

Use semantic aliases in components. Keep `Muted`, `CaptionsOn`, `ConnectionIssue`, `Selected`, `Disabled` and emphasis properties separate. Internal speaking/listening states may drive animation logic, but they must not introduce text labels into the normal-call variants.

### Prototype links to wire

Start opens preflight where needed, then Conversation. End opens Preparing Debrief, then Ready. A moment opens the transcript at the correct exchange. Practice again returns to the brief. Studio tabs preserve the same draft, Preview opens a drawer, Publish changes the visible version, and an attempt row opens its detail. Connection and review failures each have a working recovery path in the prototype.

Annotate content that is illustrative and interactions that depend on a live voice session. Figma motion is a representation of the intended behavior, not proof that a provider supports it.

---

## 12 · Voice integration and data requirements

### ElevenLabs evaluation

Try ElevenLabs against one fixed case and one actual voice/language first. Its documentation supports user interruption, turn-taking controls, session events and post-call data. Deliberate patient speech across continuous student speech remains unverified and needs its own test. Eager turn-taking at a pause does not prove that capability. [S03, S04]

Current ElevenLabs documentation distinguishes configurable Custom mode from managed Realtime mode. Realtime access is rolling out by workspace and ignores independently configured LLM, TTS and expressive-mode settings. Treat them as separate test configurations, not cumulative switches. [S06]

Custom-mode expressive delivery can be auditioned for hesitation, sighs and context-sensitive tone. Do not promise convincing coughing until tested with the chosen voice. Expressive tags must never be read aloud as literal instructions. [S07]

The instructor's product UI does not expose this configuration matrix. Provider selection and diagnostics are implementation concerns. If ElevenLabs fails a required behavior, test another compatible voice implementation against the same case and acceptance checks. OpenAI's current voice documentation is a fallback reference, not evidence that it automatically satisfies patient interruption. [S14]

### Minimum application responsibilities

| Responsibility | Contract |
|---|---|
| Case authority | Backend selects and freezes the published case, profile and rubric for the attempt. |
| Disclosure state | Records which facts may be revealed, which were actually spoken and which evidence is reliable. |
| Voice adapter | Starts/ends sessions, handles audio and translates provider events into application events. |
| Transcript store | Reconciles tentative/final turns and preserves interruption/completeness information. |
| Review worker | Produces moments and feedback from the transcript plus the pinned rubric. |
| Studio data | Stores drafts, published snapshots and attempts; excludes previews from default analytics. |

These are responsibilities, not a requirement for six services or six agents. A single backend can own them.

Do not put the full hidden case in the learner interface. The voice actor should obtain approved information from the case authority rather than receiving every hidden fact with only an instruction to keep it secret. Dynamic variables and tools are mechanisms for supplying context; they do not independently guarantee medical consistency. [S15]

For the web preview, private ElevenLabs WebRTC sessions use a server-issued conversation token; signed URLs belong to its WebSocket route. Keep permanent credentials server-side. Native mobile transport and SDK behavior must be verified separately on the chosen implementation. [S04]

### Minimum records

| Record | Required information |
|---|---|
| Published case | Stable ID/version, brief, facts, selected patient, disclosure rules, objectives, rubric, language. |
| Attempt | ID, published version, provider conversation ID, preview flag, start/end, outcome, transcript status, review status. |
| Transcript turn | Stable ID, speaker, relative time, text, provisional/final, interruption and delivered-speech confidence. |
| Disclosure event | Fact ID, trigger evidence, permitted/revealed status, linked actual transcript turns where available. |
| Key moment | ID, transcript revision, linked turns/time, type, title, exact excerpt, explanation and objective reference. |
| Objective result | Objective/rubric version, transcript revision, status, supporting turns and limitation note. |

Do not use transcript text alone as a stable key. Corrections can change text; identifiers must survive reconciliation.

### End and finalization

End locally stops microphone capture and audio promptly. The voice adapter must also terminate the provider session using its end-session operation; stopping local tracks alone does not prove that the remote session closed. Use bounded cleanup and record unconfirmed provider closure separately from the student's ended-call experience.

Persist the attempt once and move to Debrief. The server accepts provider post-call data idempotently by conversation/attempt identity, validates incoming webhook signatures and updates transcript/review status. Feedback can finish later without recreating the encounter. Audio recording is optional and must not block transcript review. [S05]

Bind every review to the transcript revision it evaluated. If delayed final data changes a quoted or assessed turn, mark affected feedback as updating and regenerate it before presenting it as current. Do not silently retain a moment that quotes superseded text. Stable turn IDs preserve navigation through corrections.

Store only what the product needs for the demo and explain transcription before starting. The foundation does not require retaining raw audio. If recordings are added for later playback, make that behavior explicit and provide corresponding playback/data handling controls.

### Debugging boundary

Diagnostics may show session IDs, model configuration, listening/processing states, latency, tools and raw disclosure transitions. Put them in an internal panel or logs. They must not appear during the student's ordinary conversation. Actionable connection and microphone errors remain visible.

---

## 13 · Later feature: continue from a key moment

### The user's mental model

"That was an important point. Let me return there, try a different response and continue talking."

The entry is in the post-call key-moment overview. A future `KeyMoment` variant adds **Continue from here** alongside **View exchange**. The action is not presented during an active original call.

### Restart behavior

For each restartable moment, define the boundary clearly, usually immediately before the student's selected response. The confirmation sheet includes the preceding patient utterance and says **You will continue from this point. Your original attempt stays saved.**

Restore the original published case, profile, disclosure state and conversation prefix before that boundary. Do not inject later facts, the original future response or the debrief's coaching text into the patient's memory. Create a branch with `parent_attempt_id` and the selected checkpoint/turn reference.

The continuation is a new practice attempt and may vary. It is not a promise to reproduce the exact original internal model state. If the snapshot is incomplete, the moment is not restartable; a plain new-practice action is the fallback.

### Minimum preparation now

Keep stable turn IDs, the published case snapshot and actual disclosure events. Define a checkpoint record that can later store the conversation prefix and disclosure state. Capturing every internal model state or implementing arbitrary audio scrubbing is not required now.

### Future frames

| ID | Frame | Behavior |
|---|---|---|
| F01 | Debrief / Restartable moment | Adds Continue from here to the existing moment card. |
| FO01 | Continue confirmation | Shows the restart boundary and preserves the original attempt. |
| F02 | Conversation / Continued attempt | Reuses M02 with a small pre-call context cue, then the ordinary immersive call. |
| F03 | Debrief / Branch | Links to the original and compares only supported objective evidence. |

These frames belong on **05 · Later replay** and are excluded from the foundation's working prototype and success claims.

---

## 14 · Design content fixture

The following is fictional sample content for Figma and a controlled voice prototype. It demonstrates the interaction design; an appropriate clinical reviewer must complete and check the clinical case before it is represented as validated training content. No treatment recommendation is part of the exercise.

### Lesson and patient

| Field | Sample content |
|---|---|
| Course label | Patient conversations |
| Lesson | Understanding the patient's routine |
| Task | Explore how the patient is managing an existing daily medication routine and clarify uncertainty. |
| Patient | Mara Weber, 46 |
| Context | Routine follow-up concerning an existing daily blood-pressure medicine; no prescription chart is supplied to the student. |
| Duration | About 4 minutes; the student can end earlier. |
| Opening | "I think things have been okay. Work has been a bit hectic." |
| Objective 1 | Invite the patient's account with an open, non-leading question. |
| Objective 2 | Clarify an ambiguous statement about the routine. |
| Objective 3 | Summarize what was understood and invite correction. |

### Stable communication facts

Mara takes a once-daily blood-pressure medicine. She missed three doses in the previous seven days. Her work schedule varies, making the routine difficult. She is concerned that admitting this will sound careless. She remembers the missed doses when asked directly.

The patient is explicitly authored as unable to recall the medicine's brand or strength and has not brought the packaging. A permitted response is: "I can't remember the name. It's the blood-pressure tablet I take once a day." This is a declared patient-knowledge limit, not a response inferred from a missing field. Medication identification is not assessed in this exercise. Complete any additional clinical facts needed for a broader live encounter before using this fixture as a clinical case; the patient must not invent them.

| Preset | Behavior |
|---|---|
| Reserved | Brief replies, minimizes inconvenience, needs specific follow-up to elaborate; answers appropriate direct questions. |
| Talkative | Digresses about shift work, returns to worries, may interject to correct a misunderstanding; accepts a respectful attempt to refocus. |

Both presets retain the same underlying facts. A preset changes delivery, not whether a medical fact exists.

### Example evidence and moments

| Example exchange | Review interpretation |
|---|---|
| Student asks what a typical week looks like; patient describes shifts. | An open question invited relevant context. |
| Patient says "Usually"; student asks how many doses were missed. | Ambiguity was clarified with a specific follow-up. |
| Student summarizes the routine difficulty and asks whether that is accurate. | Understanding was checked. |
| Patient says "Usually"; student changes subject. | A potential follow-up was not observed; describe the opportunity without claiming certainty about an alternative outcome. |

Use these examples to populate Figma. In a working app, replace them with data from the actual attempt. Label all prefilled analytic figures as sample data.

---

## 15 · Acceptance checks and build order

### Foundation acceptance

| ID | Check | Passing evidence |
|---|---|---|
| A01 | Publish and start | The mobile brief and voice session use the same published version. |
| A02 | Natural call UI | Connected call contains no normal listening/processing/speaking labels or tool traces. |
| A03 | Student interruption | Interrupt mid-sentence several times; output stops and the correction is retained. |
| A04 | Patient interjection | Demonstrate the intended behavior during a natural pause and separately during continuous student speech; record which actually works. |
| A05 | Fact consistency | Rephrase questions, introduce a false premise and revisit after interruption; required facts remain consistent. |
| A06 | Disclosure | Appropriate direct and open questions both work; broad requests do not reveal every hidden fact. |
| A07 | Clean ending | End during speech and pending work; microphone/audio stop and one attempt is retained. |
| A08 | Caption integrity | Interrupted or corrected speech does not become duplicated or unplayed evidence. |
| A09 | Useful debrief | Every quote and moment links to actual transcript turns; no invented overall score. |
| A10 | Honest partial data | Missing transcript limits the review; feedback retry does not restart the call. |
| A11 | Draft isolation | Editing/publishing changes new attempts only; active and old attempts keep their version. |
| A12 | Real analytics | Counts and denominators match recorded non-preview attempts and the selected rubric version. |
| A13 | Accessible layouts | Compact mobile, larger text, contrast, focus and labelled controls remain usable. |
| A14 | Complete prototype | All core Figma actions link to the correct destination or overlay, including recovery. |

Patient-initiated overlap is a requested realism target with an unresolved provider dependency. Do not mark A04 fully passed from student barge-in or eager turn-taking alone. Record any remaining gap openly while continuing work on the rest of the foundation.

Measure response and interruption timing from actual captured audio on the target device. Vendor model latency is not end-to-end application latency. Use measurements to tune behavior; this document makes no achieved performance claim.

### Build sequence

1. Establish Figma variables and the three mobile core screens using one coherent case.
2. Build the minimum voice lifecycle with the fixed case, captions, interruption and clean ending.
3. Persist the attempt and make transcript-based Debrief and key moments work.
4. Connect the narrow Case Studio editor, preview and publication/versioning flow.
5. Show the real attempt in Studio and add the few required aggregate counts.
6. Validate the complete loop and refine motion, spacing, copy and voice behavior.
7. Add branch/replay only after the foundation is working.

The two implementation streams can run in parallel: learner conversation/review and instructor case/publication. Agree on the small case/attempt contract before connecting them. Avoid a broad provider benchmark or a separate analytics platform.

### Foundation demo

Show an authored disclosure rule, start the published patient, let a judge have a short conversation, end it, inspect a real key moment and open the same attempt in Studio. The prototype should remain credible if the judge asks an unexpected question or handles the conversation well. Do not require a scripted mistake to make the review interesting.

---

## 16 · Sources and implementation notes

Sources were checked on 28 November 2026. Vendor capabilities and account availability can change. Product layouts, thresholds and behavior choices in this document are design decisions unless explicitly attributed to a source. No provider account, paid call, voice test or Figma implementation was performed to produce this specification.

| ID | Primary source | Used for |
|---|---|---|
| S01 | [Avelios hackaTUM 2026 challenge deck](https://hack.tum.de/wp-content/uploads/2026/11/Avelios_Pitch_HackaTUM_2026.pdf) | Challenge criteria and visual reference. |
| S02 | [Avelios website styles](https://www.avelios.com/_next/static/chunks/2k_959u1exjrr.css) | Navy, mint and blue brand tokens; retrieved official CSS. |
| S03 | [ElevenLabs conversation flow](https://elevenlabs.io/docs/eleven-agents/customization/conversation-flow) | User interruption and turn-taking settings. |
| S04 | [ElevenLabs React SDK](https://elevenlabs.io/docs/eleven-agents/libraries/react) | Session lifecycle, events and web connection/authentication. |
| S05 | [ElevenLabs post-call webhooks](https://elevenlabs.io/docs/eleven-agents/workflows/post-call-webhooks) | Delayed final transcript/analysis and webhook handling. |
| S06 | [ElevenLabs Realtime modes](https://elevenlabs.io/docs/eleven-agents/customization/realtime-models) | Managed versus custom configuration and availability. |
| S07 | [ElevenLabs expressive mode](https://elevenlabs.io/docs/eleven-agents/customization/voice/expressive-mode) | Expressive voice options and audition requirements. |
| S08 | [Google Sans official license](https://raw.githubusercontent.com/google/fonts/main/ofl/googlesans/OFL.txt) and [Google's release article](https://design.google/library/google-sans-flex-font) | Google Sans availability and OFL distribution. |
| S09 | [Apple fonts](https://developer.apple.com/fonts/) | SF Pro and Apple-platform design use. |
| S10 | [Figma font availability](https://help.figma.com/hc/en-us/articles/360039956894-Add-a-font-to-Figma) | Google and Apple fonts in Figma. |
| S11 | [shadcn theming](https://ui.shadcn.com/docs/theming) | CSS variables and semantic component theming. |
| S12 | [WCAG text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) | Text contrast targets. |
| S13 | [WCAG non-text contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html) | Required control/state contrast. |
| S14 | [OpenAI voice documentation](https://developers.openai.com/api/docs/guides/audio) | Alternative voice integration reference. |
| S15 | [ElevenLabs dynamic variables](https://elevenlabs.io/docs/eleven-agents/customization/personalization/dynamic-variables) | Runtime context mechanism; not a truth guarantee. |
| S16 | [Apple SF Symbols guidance](https://developer.apple.com/design/human-interface-guidelines/sf-symbols) and [Lucide](https://lucide.dev/) | Platform-appropriate UI icon families. |

### Decisions to resolve during implementation, without blocking Figma

Which available ElevenLabs voice/configuration best handles this case; whether true patient-initiated overlap is supported; the native mobile transport; the final clinically reviewed case content; and actual target-device latency. These are focused implementation checks. They do not reopen the agreed screen structure, dark theme, typography, disclosure model or foundation-first scope.

**Design the connected Conversation screen first, then Debrief and its moment-to-transcript interaction; use the same case to complete Practice and Case Studio.**
