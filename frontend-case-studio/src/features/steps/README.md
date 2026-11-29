# Step sheets

StepEditor edits one saved course revision and sends the entire pending draft through StudioApi.saveDraft. Existing IDs and unaffected fields survive the replacement. The lesson’s Add step action allocates one ID on opening and appends the step to that lesson’s practice steps. The read-only lesson card appears next to the editor on wide screens and within the form on narrow screens. Drag a saved practice step in the builder to move it between lessons. Switching to Exam moves the pending step to the final lesson and updates the card. The editor offers an initial five-minute duration and a neutral conversation task.

Conversation type, character and difficulty use animated keyboard-operable choices. Edit scenario opens a centered modal editor for the brief, patient role and assessment. Validation links open the relevant section and focus its control. Returning from that editor keeps the pending changes in the step sheet.

onPending reports an in-memory snapshot with the original draft revision and generated or existing step ID. Clear the snapshot on discard, save, sign-out and lost authorization. The session owner must verify the same educator and course before passing a snapshot back as restored. Stale saves compare against the latest saved draft. The educator reviews and reapplies changes before submitting again. Updated character references show the affected step and effective difficulty before acknowledgement.

After a page reload, the builder restores an open step sheet and its scenario section from the current browser history entry. It loads the saved draft and checks the step or lesson still exists.
