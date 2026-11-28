# Avelius

Avelius is an English-language simulated patient for medical interview practice. An educator publishes a path with fictional patients and step-specific objectives. Each learner call and its review stay tied to the published step and transcript revision.

The integration tests start isolated services. Run the v1 compatibility and published-path fixture encounters from the repository root. The [backend guide](backend/README.md) also covers running the services for development.

```sh
(cd backend/encounters && uv run --frozen pytest -q tests/integration/test_encounter_loop.py tests/integration/test_path_loop.py)
```

[API contracts](docs/README.md) · [Project specifications](plans_and_specs/README.md) · [Fast deployment and manual acceptance](.github/workflows/README.md)

## Demo clients

Case Studio uses an educator grant. The [native iPhone app](ios/README.md) uses a learner grant for the same published path at `https://doubleu.team/v2/`. [Demo rehearsal](plans_and_specs/FRONTEND_DEMO_SCOPE.md) · [Frontend/backend handoff](docs/frontend-backend-handoff.md)

[Production infrastructure setup](docs/first-provisioning.md)

[Production Studio and API release](docs/backend-release.md)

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

From the repository root, run all four service browser journeys through Caddy, then remove the disposable project.

```sh
(cd frontend-case-studio && STUDIO_TEST_URL=https://studio.localhost:58443 npx playwright test --config=playwright.service.config.ts)
deploy/studio-stack.sh studio-local down
```

[Service browser suite](frontend-case-studio/tests/service/README.md) · [Studio acceptance and release verification](docs/studio-verification.md)
