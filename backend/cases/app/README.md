# App

Cases API entry point is app.main:app. app.db supplies SQLAlchemy transactions and the startup probe.

`path_authoring` handles scoped v2 characters, ordered path drafts and case revisions. `python -m app.seed` also installs the unpublished v2 fixture path after migration.
