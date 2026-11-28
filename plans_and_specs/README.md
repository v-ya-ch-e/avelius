# Plans and specifications

- The [design and requirements handoff](Avelius_Design_and_Requirements.md) defines the learner and educator screens, the fictional demo case, and the foundation acceptance checks.
- The [backend specification](BACKEND_SPEC.md) defines the FastAPI services, HTTP and voice contracts, PostgreSQL tables, and verification for those screens.
- The [backend implementation plan](BACKEND_PLAN.md) assigns those contracts to Codex subagents, gives each work package an acceptance test, and includes the coordinator launch prompt.
- The [deployment specification](DEPLOYMENT_SPEC.md) defines the production Compose stack on EC2, its RDS database, and the tests a push to `main` must pass before deployment.
- The [deployment implementation plan](DEPLOYMENT_PLAN.md) orders the work from service prerequisites through the first verified release and recovery. The [AWS setup handoff](../docs/HUMAN_DEPLOYMENT.md) lists the account owner's part.

[Single-presenter live demo and frontend scope](FRONTEND_DEMO_SCOPE.md)
