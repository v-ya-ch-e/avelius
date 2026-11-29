# Case Studio

Case Studio is the educator workspace for doubleU. Next.js exports fixed App Router pages. The browser resolves object IDs at runtime. The build uses the locally packaged Google Sans font and needs no API, credentials or educator data.

## Run locally

For educator registration and email sign-in, start the disposable HTTPS workspace from this directory. It uses local fictional data and a persistent Compose volume.

```sh
npm run dev:accounts
```

Open the URL printed by the script using the disposable CA. The default is `https://studio.localhost:58443`. For a custom port, pass the same `STUDIO_PORT` to the HTTPS stack and the Next.js development server. [Local HTTPS setup](../deploy/README.md)

For hot reload, use Node 24.22.3 and its bundled npm 11.19.1.

```sh
npm ci
npm run dev
```

The Next.js development server forwards the workspace API to `https://doubleu.team` for use with a scoped team credential. Its sign-in screen links to the local HTTPS workspace for account registration and sessions.

## Verify the export

```sh
npm run lint
npm run typecheck
npm run test:unit
npm run build
```

The release builder uses `node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530`. Runtime assets, including the Latin Google Sans variable font licensed under the SIL Open Font License, are emitted under `out/_next/static/`.

## Educator workspace

Use the moon and sun appearance switch on the sign-in screen or in the workspace sidebar. The browser remembers the theme for the current origin.

Open the deployed origin or disposable TLS ingress and sign in or create an educator account. The browser restores valid cookie sessions across tabs and reloads. The server grants access to courses and reusable characters independently. Use **Courses** and **Characters** for authoring, and **Student results** to review learner performance by publication.

During the rollout, **Use a team credential** opens the separate grant-based sign-in. When accounts are disabled that screen opens directly. A team credential stays scoped to the current tab and the course IDs granted to it.

The builder groups steps under their lessons. Add, rename and reorder lessons, remove empty lessons and change a step’s lesson in the step editor. Each step save includes its case and rubric. Create courses from **Courses → Add course**. A publication freezes the reviewed revision. [Studio API contracts](../docs/studio-contracts.md) · [Local TLS development](../deploy/README.md)
