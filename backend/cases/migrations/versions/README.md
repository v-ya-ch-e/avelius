# Versions

Append Alembic revisions for the owned schema here, in dependency order.

Revision `cases_0005` adds optional lesson layouts to course revisions. Earlier rows retain their original content and derive their lessons on read. Revision `cases_0006` stores optional lesson descriptions separately from the layout for backward-compatible reads. Keep both additive columns during an application rollback.
