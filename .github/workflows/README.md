# Avelius CI

Each pull request targeting `main` and each push to `main` gets one workflow. The first job compares the PR with its merge base or the push with its previous tip, including deleted and renamed files. It ignores Markdown. A newer revision of the same PR cancels its obsolete checks.

| Changed files | Jobs |
|---|---|
| Backend services or shared backend contracts | Backend fixtures and release infrastructure checks. Shared contracts also run both available clients. |
| Local backend tools, tests or development database | Backend fixtures |
| Deployment configuration or scripts | Infrastructure validation. The database bootstrap and its tests also run backend fixtures. The production API manifest, proxy, activation script and isolated release proof inputs run the full backend release gates. |
| Studio or iOS | Build and test the affected client. Shared design assets and tokens select both available clients. |
| CI workflow or its selector | All available checks |
| Markdown only | Change detection only |

An integrated deployment requires a main push that changes production inputs and successful service, infrastructure, Studio, candidate and available iOS checks. Candidate jobs operate on the exact images built in the preceding jobs. The [release runbook](../../docs/backend-release.md) covers activation and recovery.

Select **Actions → Avelius CI → Run workflow** for a full check of the selected branch. Manual runs exercise verification.

The Case Studio job installs the package's pinned Node and locked dependencies, runs lint, types and component tests, and extracts the static export from the candidate Caddy image for browser tests. The candidate job then probes the same image with isolated TLS, Cases, Encounters, PostgreSQL and worker services and exercises the W10 browser journey and rollback. Changes to the Studio package and candidate ingress select this job.

On main, selecting the `live_smoke` option runs the isolated paid provider check described in the [release runbook](../../docs/backend-release.md#paid-acceptance-run).
