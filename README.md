# Avelius

Avelius is an English-language simulated patient for medical interview practice. An educator publishes a path with fictional patients and step-specific objectives. Each learner call and its review stay tied to the published step and transcript revision.

Start and seed the local services using the [backend setup and test commands](backend/README.md). With the disposable stack running, exercise the complete fixture encounter from the repository root.

```sh
(cd backend/encounters && uv run --frozen pytest -q -s tests/integration/test_path_loop.py)
```

[API contracts](docs/README.md) · [Project specifications](plans_and_specs/README.md)

[Production infrastructure setup](docs/first-provisioning.md)

[Connect a frontend to the HTTPS API](docs/backend-release.md)

[Case Studio](frontend-case-studio/README.md) uses the Node version pinned in its package. From the repository root:

```sh
cd frontend-case-studio
npm ci
npm run dev
```

Run `npm run lint`, `npm run typecheck`, `npm run test:unit` and `npm run build` in that directory. Install Chromium with `npx playwright install chromium --only-shell`, then run `npm run test:e2e` against the exported site.

For service-backed Studio verification, start a disposable local stack with `deploy/studio-stack.sh studio-local`. Open `https://studio.localhost:58443` with the fixture CA reported by the script. Issue a short-lived test credential with the local fixture issuer from the Encounters project.

```sh
cd backend/encounters
uv run --frozen python ../tools/demo_token.py --fixture --role educator --subject educator-local \
  --path 00000000-0000-0000-0000-0000000003e8 \
  --character 00000000-0000-0000-0000-0000000003f3 \
  --character 00000000-0000-0000-0000-0000000003f4
```

The [service browser suite](frontend-case-studio/tests/service/README.md) exercises publication, synthetic calls and evidence through Caddy. Stop and remove this disposable project with `deploy/studio-stack.sh studio-local down`.
