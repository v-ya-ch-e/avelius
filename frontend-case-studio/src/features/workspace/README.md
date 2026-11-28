# Educator workspace

WorkspaceShell supplies the sidebar, educator account control and breadcrumbs. Its optional navigation guard runs synchronously before in-app navigation. PathsCatalogue links each authorized row to the fixed builder route.

PathBuilder renders the saved revision. The page owns URL selection, mutation acknowledgements and any editor. Supply the selected ID and onSelect for history and direct visits. onReorder receives the complete ordered list of step IDs and the expected draft revision. Resolve it after replacing the saved draft and reject when the server cannot confirm a move. Only confirmed state is rendered. Key the builder by path ID to reset transient interaction state on a path change.

BuilderToolbar accepts the service-derived publication state and the page's preview and publish actions. The inspector can receive an attempt navigation callback for a published step.
