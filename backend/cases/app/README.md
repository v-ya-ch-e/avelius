# App

Cases API entry point is app.main:app. app.db supplies SQLAlchemy transactions and the startup probe.

`path_authoring` handles scoped characters, ordered path drafts and case revisions. `path_publications` compiles the draft for educator assignment review and immutable publication. `python -m app.seed` installs the unpublished fictional teaching path after migration.

`account_auth` manages Studio cookie sessions, learner device sessions and private principal resolution. `account_credentials` owns identifier normalization, password checks and Argon2id verification. See the [account API](../../../docs/account-api.md) for supported operations.
