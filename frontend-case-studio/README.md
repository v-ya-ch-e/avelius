# Case Studio

Case Studio is Avelius’s educator workspace. Next.js exports five fixed App Router pages. The browser resolves object IDs at runtime. The build uses the locally packaged Google Sans font and needs no API, credentials or educator data.

## Run locally

Use Node 24.22.3 and its bundled npm 11.19.1. From this directory run the following commands.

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
```

The release builder uses `node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530`. Runtime assets, including the Latin Google Sans variable font licensed under the SIL Open Font License, are emitted under `out/_next/static/`.

## Educator workspace

Open the deployed origin or disposable TLS ingress and enter a team-issued educator credential. The server grants access to paths and reusable characters independently. Reload resumes a valid educator session in the same tab. Learning paths and Characters are the two primary destinations.

Each lesson save includes its private case and rubric. Learner preview reads the saved server projection and opens no call. A publication freezes the reviewed revision. [Studio API contracts](../docs/studio-contracts.md) · [Local TLS development](../deploy/README.md)
