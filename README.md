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
