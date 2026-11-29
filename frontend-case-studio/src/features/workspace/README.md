# Educator workspace

WorkspaceShell keeps the sidebar and educator account mounted across authenticated routes. The account button displays the signed-in account name or **Educator** for team credential access. WorkspacePage displays breadcrumbs beside the toolbar and provides the content landmark. From Characters, the sidebar resumes the last Courses location, either the catalogue or an authorized course selection. The Courses breadcrumb opens the catalogue. PathsCatalogue links each authorized row to the builder.

The catalogue summarizes course statuses and displays descriptions and structure counts in rows separated by rules. The builder displays the course description beneath its title. Descriptions longer than three visible lines can be expanded and collapsed. EditCourseDetails opens from both screens and changes a title or description against the opened draft revision. After a stale save it shows the latest details and keeps the fields the educator changed for review. A confirmed save updates the current screen in place.

The empty catalogue gives the first-course action primary emphasis. The builder opens the course invitation dialog, which loads or creates one reusable link. Keep invitation codes in the share link's fragment, preserve the idempotency key for a retry and confirm replacement before sending it. [Account API](../../../../docs/account-api.md#courses-and-invitations)

CourseBuilder renders saved lessons, descriptions and steps. The lesson dialog edits the title and optional learner-facing description. Pointer and keyboard handles reorder lessons and place practice steps within or between lessons. The final exam follows the last lesson. The page owns URL selection, step editing and save acknowledgements. Reordering submits the complete draft and expected revision, with the previous order restored when the save fails. Key the builder by course ID to reset transient state when switching courses.

BuilderToolbar accepts the service-derived publication state and the page's publish action. The inspector can receive an attempt navigation callback for a published step.
