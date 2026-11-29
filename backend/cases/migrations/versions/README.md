# Versions

Append Alembic revisions for the owned schema here, in dependency order.

Revision `cases_0005` adds optional lesson layouts to course revisions. Earlier rows retain their original content and derive their lessons on read. Revision `cases_0006` stores optional lesson descriptions separately from the layout for backward-compatible reads. Keep both additive columns during an application rollback.

Revision `cases_0007` adds accounts, browser and device sessions, rotating refresh credentials and shared access rate counters. Keep this revision during an application rollback once any account exists.

Revision `cases_0008` adds course owners, invitations, enrollment, character and archive grants, and legacy cutover records. Existing course, character and publication rows keep their identifiers and revisions.
