# Avelius

Avelius is an English-language simulated patient for medical interview practice. An educator publishes a path with fictional patients and step-specific objectives. Each learner call and its review stay tied to the published step and transcript revision.

Start and seed the local services using the [backend setup and test commands](backend/README.md). With the disposable stack running, exercise the complete fixture encounter from the repository root.

```sh
(cd backend/encounters && uv run --frozen pytest -q -s tests/integration/test_path_loop.py)
```

[API contracts](docs/README.md) · [Project specifications](plans_and_specs/README.md)

[Production infrastructure setup](docs/first-provisioning.md)

[Connect a frontend to the HTTPS API](docs/backend-release.md)
