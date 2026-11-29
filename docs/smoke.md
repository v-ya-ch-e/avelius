# Verify the published path on an iPhone

Use fictional content and separate educator and learner grants for one path. Run the automated checks listed in the [CI guide](../.github/workflows/README.md). Release activation has its own [read-only HTTPS checks](backend-release.md). The checks below cover the product journey on a physical iPhone.

1. Open Learn offline before adding a grant. Explore a scripted call without microphone permission. Sign in to an unpublished path and confirm Learn waits for publication.
2. Assign a character and objectives to a practice step. Preview it in Studio and check that switching steps leaves attempt counts unchanged. Publish and check that the waiting iPhone loads the published order and brief. Republish with a brief open and confirm that the learner reviews the new brief before Start.
3. Start the published call. Check silence before the learner speaks, a natural reply after a greeting, interruption, mute, captions and simulated noise. Republish while the call is active. Confirm End stops local audio immediately. Check a dropped connection and retry End after a lost response.
4. Open the debrief while it prepares. Match the publication, assignment, attempt and transcript revision in Studio and on iPhone. Verify that the review cites heard turns and the attempt still uses its original publication. Replay a moment and return to the original review. Relaunch and verify the server’s progress.
5. Finish the final exam. Verify that the learner sees its criteria only after ending the connected call. See the [application acceptance checks](../plans_and_specs/APP_SPEC.md#acceptance-checks) for disclosure, partial evidence and accessibility cases.

Record the device, publication and attempt IDs, transcript revision, end-of-speech to audible reply and interruption to silence. Keep physical-device observations separate from scripted fixture results.
