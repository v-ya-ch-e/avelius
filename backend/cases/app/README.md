# App

Cases API entry point is app.main:app. app.db supplies SQLAlchemy transactions and the startup probe.

`path_authoring` handles scoped characters, ordered path drafts and case revisions. `path_publications` compiles the draft for educator assignment review and immutable publication. `python -m app.seed` installs the unpublished fictional teaching path after migration.
