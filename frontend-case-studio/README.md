# Case Studio

Case Studio is Avelius’s educator workspace. Next.js exports five fixed App Router pages. The browser resolves object IDs at runtime. The build uses the locally packaged Google Sans font and needs no API, credentials or educator data.

## Run locally

Use Node 24.22.3 and its bundled npm 11.19.1. Python 3 serves the export for the browser test. From this directory run the following commands.

```sh
npm ci
npm run dev
```

## Verify the export

```sh
npm run lint
npm run typecheck
npm run test:unit
npm run build
npx playwright install chromium --only-shell
npm run test:e2e
```

Playwright starts a loopback static server on port 4187 and reads the built files in `out/`. Set `STUDIO_TEST_URL` to exercise an already running development or test ingress. Use only fictional data with the browser suite.

The release builder uses `node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530`. Runtime assets, including the Latin Google Sans variable font licensed under the SIL Open Font License, are emitted under `out/_next/static/`.

## Educator workspace

Open the deployed origin or disposable TLS ingress and enter a team-issued educator credential. The server grants access to paths and reusable characters independently. Reload requires credential re-entry. Learning paths and Characters are the two primary destinations. Select a published step and choose **View attempts** for its publication history, recorded calls and transcript evidence.

Each lesson save includes its private case and rubric. Learner preview reads the saved server projection and opens no call. A publication freezes the reviewed revision. [Acceptance record](../docs/studio-verification.md) · [Browser service handoff](../docs/studio-contracts.md) · [Local TLS stack](../deploy/README.md) · [Service browser checks](tests/service/README.md)
