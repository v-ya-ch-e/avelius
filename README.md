<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="ios/Avelius/Assets.xcassets/AppIcon.appiconset/AppIcon-Dark.png">
    <img src="ios/Avelius/Assets.xcassets/AppIcon.appiconset/AppIcon.png" alt="doubleU app icon" width="96">
  </picture>
</p>

<h1 align="center">doubleU</h1>

<p align="center">
  <strong>A patient to practise with</strong><br>
  A live, English-language simulated patient for medical students.<br>
  Speak to a fictional patient on iPhone, then review what happened in your own conversation.
</p>

<p align="center">
  <a href="https://doubleu.team/">Case Studio</a> ·
  <a href="ios/README.md">iPhone setup</a> ·
  <a href="https://hack.tum.de/challenges/">hackaTUM 2026 · Avelios VIP challenge</a>
</p>

## Why we built it

Practising with a trained patient actor takes scheduling. A student who wants another turn at a difficult question may have to wait for the next session. We built doubleU so they can sit down with a fictional patient, ask a follow-up out loud, and see what that question actually uncovered.

The patient has an authored history and a distinct personality. They speak in everyday English and reveal details as the interview gives them a reason to do so. The learner can pause, interrupt, and change direction as they would in a conversation.

## The practice loop

| | What happens |
| --- | --- |
| **Publish in Case Studio** | An educator orders lessons, assigns fictional patients to steps, and writes communication objectives. Publishing freezes the assignments and criteria for a course version. |
| **Call on iPhone** | The learner opens the assigned case and starts the interview. Practice can show objective progress. The final exam conceals the patient’s identity and the assessment criteria until the debrief. |
| **Review the same attempt** | The learner gets a recap, a concrete next step, and links to the transcript. The educator can inspect the same attempt in Studio. When a practice moment has a checkpoint, the learner can retry it and keep the original attempt. |

## Try doubleU

- **iPhone sample.** Open `ios/Avelius.xcodeproj` in Xcode, run the **Avelius** scheme, and choose **Try sample**. Explore fictional cases, a scripted call, and its debrief without a backend account. A signed build with an enrolled learner account or a scoped learner grant opens published courses. [iPhone setup](ios/README.md)
- **Case Studio.** Open the hosted workspace with educator access. For a disposable local account workspace, start Docker with Compose v2 and run the following. The setup guide covers trusting the local CA. [Hosted Studio](https://doubleu.team/) · [Local HTTPS setup](deploy/README.md)

  ```sh
  cd frontend-case-studio
  npm run dev:accounts
  ```

- **Studio development.** Use Node 24.22.3 and npm 11.19.1. From `frontend-case-studio`, run `npm ci` and `npm run dev` for hot reload. Run `npm run lint`, `npm run typecheck`, and `npm run test:unit` for fast checks. [Studio setup](frontend-case-studio/README.md)

## How it works

- **SwiftUI and AVFoundation** power the iPhone app. **Next.js and TypeScript** power the educator workspace.
- **FastAPI and PostgreSQL** back two services. Cases owns course authoring and publication. Encounters owns calls, transcript revisions, and assessment. Each attempt retains the published patient and rubric it started with.
- **OpenAI GPT-Live** plays the patient in a private session that receives the published patient role. A separate assessment worker uses the **OpenAI Responses API** to evaluate authored objectives against assessable turns. The app reports patient audio playback so the review can exclude speech that never reached the learner.

### Repository guide

[Product specifications](plans_and_specs/README.md) · [Backend setup and tests](backend/README.md) · [API and media contracts](docs/README.md) · [CI checks](.github/workflows/README.md) · [Release runbook](docs/backend-release.md)
