# Educator workspace

WorkspaceShell supplies the sidebar, educator account control and breadcrumbs. Its optional navigation guard runs synchronously before in-app navigation. PathsCatalogue links each authorized row to the fixed builder route.

CourseBuilder renders ordered lessons and their steps from the saved revision. It handles lesson management and reorders steps within a lesson. The page owns URL selection, step editing and save acknowledgements. Lesson changes and moves send the complete draft and expected revision to the page. Key the builder by course ID to reset transient state when switching courses.

BuilderToolbar accepts the service-derived publication state and the page's preview and publish actions. The inspector can receive an attempt navigation callback for a published step.
