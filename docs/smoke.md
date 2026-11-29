# Verify the published path on an iPhone

Use fictional content and separate educator and learner grants for one path. Run the automated checks listed in the [CI guide](../.github/workflows/README.md). Release activation has its own [read-only HTTPS checks](backend-release.md). The checks below cover the product journey on a physical iPhone.

1. Open Learn offline before adding a grant. Explore a scripted call without microphone permission. Sign in to an unpublished path and confirm Learn waits for publication.
2. Assign a character and objectives to a practice step. Review the saved assignment in Studio. Publish and check that the waiting iPhone loads the published order and brief. Republish with a brief open and confirm that the learner reviews the new brief before Start.
3. Start the published call. Check silence before the learner speaks, a natural reply after a greeting, interruption, mute, captions and simulated noise. Republish while the call is active. Confirm End stops local audio immediately. Check a dropped connection and retry End after a lost response.
4. Open the debrief while it prepares. Match the publication, assignment, attempt and transcript revision in Studio and on iPhone. Verify that the review cites heard turns and the attempt still uses its original publication. Replay a moment and return to the original review. Relaunch and verify the server’s progress.
5. Finish the final exam. Verify that the learner sees its criteria only after ending the connected call. See the [application acceptance checks](../plans_and_specs/APP_SPEC.md#acceptance-checks) for disclosure, partial evidence and accessibility cases.

For live practice, use a published fictional case with partial and full criteria. Notice when the banner appears relative to the supporting exchange, and confirm that VoiceOver announces it and the controls remain visible at larger text sizes. Demonstrate all goals and let the patient finish the audible farewell. Confirm the same attempt opens in the summary and Studio records an automatic end. Repeat and interrupt the farewell, ask a follow-up, and drop the connection before playback completes. Check that these paths keep manual End or connection recovery available. Record observed marking latency and whether the provider generated the farewell after the cue.

Record the device, publication and attempt IDs, transcript revision, end-of-speech to audible reply and interruption to silence. Keep physical-device observations separate from scripted fixture results.

## Accounts and enrollment

Use an isolated HTTPS deployment with fictional accounts and a signed build for the same host. In Studio, register two educators. Create the first course with one account and verify the other cannot see its draft, characters, invitation or evidence. Close all browser processes and reopen the same profile. Check the restored builder and watch a second tab when signing out. Check that the original cookie is rejected after logout.

From a message or Notes on the iPhone, open the course link before publication. Try it with the app closed and while the app is running. Register a learner, choose **Enroll** and verify the waiting screen. Use a second learner to check course isolation before enrollment and attempt isolation afterward. Open the fallback in a browser, copy the code and use the paste entry. Repeat enrollment and replace the invitation. Verify the old code fails for new enrollment and the existing member still has the course. Publish the draft and verify Learn refreshes to the published course. Expire the access token on the staging stack, re-enter the app and confirm the selected course still loads after automatic refresh.

Complete Start, Join, End and review from the published step, matching the attempt and publication IDs in Studio and on the learner client. Repeat with a migrated fictional subject and use the same attempt to test reauthentication during End recovery. Rehearse a paused signup, paused enrollment and a rollback to the preceding account-capable release. [Release configuration](backend-release.md#account-rollout)
