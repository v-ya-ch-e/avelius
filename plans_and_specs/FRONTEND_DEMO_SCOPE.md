# Single-presenter live demo

One educator uses the desktop workspace to prepare the path. One learner uses the native SwiftUI iPhone app. Both clients connect to `https://doubleu.team/v2/` with separate educator and learner grants for the same path. The active [learner prototype](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius?node-id=73-4) and [educator prototype](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius?node-id=113-4) define the current scope.

| Owner | Deliverable |
| --- | --- |
| Desktop | Path builder, character catalogue, editable character, practice and exam forms, draft preview, revision-aware saves and publication |
| iOS | Published path, briefs, permission and transcription notice, live audio and captions, mute, call noise, interruption and End, results, transcript, moment replay and exam |
| Backend | Path and character snapshots, version pins, progress and result policy, voice bindings, single-presenter access, replay checkpoint reconstruction |
| Integration | Compare both clients against Figma, rehearse with real audio on an iPhone and record timing, revision and attempt identifiers |

## Run the demo

1. Keep the learner path open. Update Mara’s step in Studio, save, and publish. Verify the new version appears within two seconds of commit under healthy foreground conditions.
2. Publish again with a brief open. Verify the learner sees the updated brief before starting. Publish during a call and verify the original version stays pinned.
3. Allow the microphone, speak, interrupt a patient reply, mute, toggle captions, change call noise and confirm End. Check local silence immediately. Measure end-of-speech to audible reply and interruption to silence on physical hardware.
4. Open the summary while the review is preparing. Confirm new evidence appears automatically. Inspect a moment and its neighboring turns, replay it, then return to the original result. Reconnect after a short outage and repeat End after response loss.
5. Finish Eva’s exam, view the grading criteria, return to Learn, and relaunch. Progress belongs to the same learner. Exam criteria become visible after the exam.

The server provides all published lessons, character assignments, progression and results. Without a learner account the iPhone shows a labeled five-patient offline sample. A connected learner waits for the first publication. Use one stable demo learner and fictional clinical content. For wire formats and deployment dependencies see the [frontend/backend handoff](../docs/frontend-backend-handoff.md).
