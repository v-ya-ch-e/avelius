# doubleU

doubleU is an English-language simulated patient for medical interview practice. Educators publish courses with ordered lessons, fictional patients and step-specific objectives. Each learner call and review stay tied to the published assignment and transcript revision.

[Product specifications](plans_and_specs/README.md) · [API contracts](docs/README.md) · [CI checks](.github/workflows/README.md)

- Start the local Case Studio account workspace with `npm run dev:accounts` from `frontend-case-studio`. For hot reload, use the pinned Node version, then run `npm ci` and `npm run dev`. Run `npm run lint`, `npm run typecheck` and `npm run test:unit` to verify changes. [Case Studio setup](frontend-case-studio/README.md)
- The [iPhone app](ios/README.md) includes an offline sample and connects to published courses with a learner grant.
- The [backend guide](backend/README.md) covers local development and both Python test suites. The [release runbook](docs/backend-release.md) covers the production Studio and API.
