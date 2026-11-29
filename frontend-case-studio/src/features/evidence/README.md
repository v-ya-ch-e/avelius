# Publication evidence

Mount `Evidence` inside the authenticated attempts route with the selected path, step, publication and optional attempt ID. It reads version history, original learner attempt pages and objective counts from Cases and Encounters. The parent updates the URL on selection. Pagination cursors stay with their publication and step.

Step activity shows the outcome distribution as a doughnut chart with a total and labelled counts, including practice calls that ended automatically after the objectives were met. Expand Objective coverage to inspect the per-objective counts.

The selected attempt loads its educator pin, assessment and transcript by revision. The information icon opens Developer details with identifiers, versions and raw statuses. Call timeline opens a scrollable chat with learner and patient messages and compact notices for consecutive missing wording. Selecting an assessment quote expands the chat, focuses its original turn and highlights the excerpt.

The view checks for revisions every five seconds while visible, on returning to the tab and on manual refresh. Changing revision invalidates the transcript and selected quote. Only confirmed wording at a cited stable turn ID can support a highlight. Independent loading, denied, unavailable and zero states do not supply invented counts. Reprocessing an eligible failed assessment uses the same attempt ID.
