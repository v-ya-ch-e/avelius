# Shared components

The ui directory contains the reusable shadcn controls. Feature screens compose them with their own state.

`EditorSheet` provides the shared right-hand editors. Its close button, Cancel and Escape use the same discard confirmation for unsaved changes.

`StudioNotifications` hosts the shared top overlay. `StudioNotification` uses it for brief confirmations and persistent notices with recovery actions.

`StudioWordmark` displays the doubleU mark and name. The active theme sets its color and the white startup layer uses the light-surface color.
