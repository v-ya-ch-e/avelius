# Plans and specifications

- The [application specification](APP_SPEC.md) defines the published learning path, practice and exam calls, evidence-based review, moment retry, educator workflows and acceptance checks.
- The [Case Studio frontend specification](CASE_STUDIO_FRONTEND_SPEC.md) defines the educator’s desktop screens, lesson and character editing, preview and publication, service dependencies and browser acceptance checks.
- The [Case Studio frontend implementation plan](CASE_STUDIO_FRONTEND_PLAN.md) assigns parallel Next.js and shadcn/ui work in `frontend-case-studio/`, defines service-backed acceptance gates and integrates the tested web build into the existing Compose release.
- The [backend specification](BACKEND_SPEC.md) defines the target OpenAI Realtime call, path publication, private role card, asynchronous OpenAI Responses assessment, replay and compatibility contracts.
- The [backend implementation plan](BACKEND_PLAN.md) assigns parallel work packets, dependencies, shared-file ownership, acceptance tests and rollout gates for the new backend.
- The [deployment specification](DEPLOYMENT_SPEC.md) defines the production Compose stack on EC2, its RDS database, and the tests a push to `main` must pass before deployment.
- The [deployment implementation plan](DEPLOYMENT_PLAN.md) orders the work from service prerequisites through the first verified release and recovery. The [AWS setup handoff](../docs/HUMAN_DEPLOYMENT.md) lists the account owner's part.
