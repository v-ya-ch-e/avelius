# Step sheets

StepEditor edits one saved course revision and sends the entire pending draft through StudioApi.saveDraft. Existing IDs and unaffected fields survive the replacement. Adding a practice step allocates one ID on opening and appends the step to the selected lesson’s practice steps. The Lesson field moves it to another lesson. The editor offers an initial five-minute duration and a neutral conversation task. The educator can change both in Case content and assessment.

Topic suggestions preserve the current title until the educator chooses the suggested wording. Rubric suggestions describe one assessable objective each. The editor previews the proposed evidence and lets the educator append it or explicitly replace an existing objective while retaining its ID and references. Case content and assessment edits the same pending draft.

onPending reports an in-memory snapshot with the original draft revision and generated or existing step ID. Clear the snapshot on discard, save, sign-out and lost authorization. The session owner must verify the same educator and course before passing a snapshot back as restored. Stale saves compare against the latest saved draft. The educator reviews and reapplies changes before submitting again. Updated character references show the affected step and effective difficulty before acknowledgement.
