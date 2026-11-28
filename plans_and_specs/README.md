# Plans and specifications

- The [application specification](APP_SPEC.md) defines the published learning path, practice and exam calls, evidence-based review, moment retry, educator workflows and acceptance checks.
- The [backend specification](BACKEND_SPEC.md) defines the FastAPI services, HTTP and voice contracts, PostgreSQL tables, and verification for those screens.
- The [deployment specification](DEPLOYMENT_SPEC.md) defines the production Compose stack on EC2, its RDS database, and the tests a push to `main` must pass before deployment.
- The [deployment implementation plan](DEPLOYMENT_PLAN.md) orders the work from service prerequisites through the first verified release and recovery. The [AWS setup handoff](../docs/HUMAN_DEPLOYMENT.md) lists the account owner's part.
- The [single-presenter demo scope](FRONTEND_DEMO_SCOPE.md) covers client ownership and live rehearsal checks.
