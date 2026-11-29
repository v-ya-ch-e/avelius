# Case Studio

Case Studio is Avelius’s educator workspace. Next.js exports five fixed App Router pages. The browser resolves object IDs at runtime. The build uses the locally packaged Google Sans font and needs no API, credentials or educator data.

## Run locally

Use Node 24.22.3 and its bundled npm 11.19.1. From this directory run the following commands.

```sh
npm ci
npm run dev
```

Open `http://localhost:3000` and enter a team-issued educator credential. The development server forwards `/v2` requests to `https://doubleu.team`. Saves and publication requests reach that backend. Use the disposable TLS stack for isolated data.

## Verify the export

```sh
npm run lint
npm run typecheck
npm run test:unit
npm run build
```

The release builder uses `node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530`. Runtime assets, including the Latin Google Sans variable font licensed under the SIL Open Font License, are emitted under `out/_next/static/`.

## Educator workspace

**Light theme** is available on the sign-in screen and in the workspace sidebar. The browser remembers the theme for the current origin.

Open the deployed origin or disposable TLS ingress and enter a team-issued educator credential. The server grants access to courses and reusable characters independently. Reload resumes a valid educator session in the same tab. Courses and Characters are the two primary destinations.

The builder groups steps under their lessons. Add, rename and reorder lessons, remove empty lessons and change a step’s lesson in the step editor. Each step save includes its case and rubric. Learner preview reads the saved server projection and opens no call. A publication freezes the reviewed revision. [Studio API contracts](../docs/studio-contracts.md) · [Local TLS development](../deploy/README.md)
