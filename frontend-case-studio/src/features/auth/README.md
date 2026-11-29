# Studio authentication screens

`StudioAuthScreen` renders sign-in and educator registration through the session owner's promised callbacks. The screen owns form validation, keyboard focus, password visibility and inline errors. The existing appearance selector remains available before sign-in.

Email uses the username autocomplete token. Password uses current-password or new-password and permits paste. The form passes password whitespace through to the API. Form data stays in the current document and switching modes clears the password. Session restoration and revocation belong to the root session.

Pass `onLegacyAccess` to offer temporary team credential access from sign-in. The callback opens the root-owned credential flow.
