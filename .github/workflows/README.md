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

An automatic backend deployment requires a main push that changes the production service images or the files installed with the release. The deploy job waits for every selected check. The [release runbook](../../docs/backend-release.md) covers activation and recovery.

Select **Actions → Avelius CI → Run workflow** for a full check of the selected branch. Selecting `main` also requests a production release.

Selecting the live_smoke option on main runs the isolated paid provider check described in the backend release runbook. The default manual selection still requests a release.
