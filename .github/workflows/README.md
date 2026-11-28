# Avelius workflows

**Avelius CI** runs fast checks on pull requests and main pushes. Markdown-only changes skip the workflow. The classifier checks release scripts and Compose syntax. A backend change runs the Python package tests against one disposable PostgreSQL database. Changes to Studio or its shared contracts also run TypeScript and component tests. iOS-only changes do not trigger a deployment.

A production application or Compose change on main proceeds to the protected release job. Reuse immutable ECR images for unchanged service inputs. The host runs migrations, readiness and read-only HTTPS checks. Changes confined to release tooling take effect on the next application release. Operators can use the manual `deploy` input on main to apply them earlier. [Release operations](../../docs/backend-release.md)

**Full acceptance** is an optional manual workflow for container integration, browser journeys, the iOS simulator build and rollback rehearsal. The team can check a live call directly. Selecting `live_smoke` in **Avelius CI** on main runs the separately bounded paid test. [Paid verification](../../docs/backend-release.md#paid-acceptance-run)
