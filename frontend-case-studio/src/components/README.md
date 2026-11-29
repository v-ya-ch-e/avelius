# Shared components

The ui directory contains the reusable shadcn controls. Feature screens compose them with their own state.

`EditorSheet` provides the shared right-hand editors. Its close button, Cancel and Escape use the same discard confirmation for unsaved changes.

`FloatingEditorCard` moves a read-only preview from its source to the left of an editor sheet and returns it on dismissal. It places the preview inside the sheet on narrow or short screens.

`StudioNotifications` hosts the shared top overlay. `StudioNotification` uses it for brief confirmations and persistent notices with recovery actions.

`StudioWordmark` displays the doubleU mark and name. The active theme sets its color and the white startup layer uses the light-surface color.

`StudioViewport` keeps mobile dialogs and editor sheets within the visible area when the on-screen keyboard resizes only the visual viewport.
