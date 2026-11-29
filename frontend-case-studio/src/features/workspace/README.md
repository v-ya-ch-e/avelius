# Educator workspace

WorkspaceShell keeps the sidebar and educator account mounted across authenticated routes. WorkspacePage supplies the toolbar and content landmark while a route loads or displays its data. PathsCatalogue links each authorized row to the fixed builder route.

CourseBuilder renders saved lessons, descriptions and steps. The lesson dialog edits the title and optional learner-facing description. Pointer and keyboard handles reorder lessons and place practice steps within or between lessons. The final exam follows the last lesson. The page owns URL selection, step editing and save acknowledgements. Reordering submits the complete draft and expected revision, with the previous order restored when the save fails. Key the builder by course ID to reset transient state when switching courses.

BuilderToolbar accepts the service-derived publication state and the page's publish action. The inspector can receive an attempt navigation callback for a published step.
