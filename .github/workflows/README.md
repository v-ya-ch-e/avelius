# Avelius CI

Pull requests and main pushes run fast checks for affected components. Markdown-only changes skip the workflow.

- Python unittest checks the release tooling. CI also parses the shell scripts and validates Compose configuration.
- Cases and Encounters run pytest in-process against one disposable PostgreSQL service. The Cases check confirms the migrated schema is at the packaged Alembic head before testing course authoring and publication.
- Studio runs ESLint, TypeScript and Node-based Vitest tests.
- iOS type-checks Swift against the iPhone SDK, validates the Xcode project file, checks course access and session renewal with fictional HTTP responses, verifies invitation URL parsing, and checks the phone-line effect with offline audio rendering.

An application or Compose change on main proceeds to the protected release job. The host runs migrations and readiness checks, then verifies Studio and the learner HTTPS routes before switching the release pointer. A manual run with the `deploy` input can release deployment-tooling changes. [Release operations](../../docs/backend-release.md)
