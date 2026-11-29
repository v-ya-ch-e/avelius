# Avelius for iPhone

Open the profile on Learn and use **Appearance** to choose **Light** or **Dark**. The change applies immediately throughout the app, including the open sheet, and is saved on this device. Dark is the initial appearance.

Open Avelius.xcodeproj in Xcode, select the Avelius scheme, choose the signing team and run on an iPhone running iOS 17 or later. Learn opens immediately. Open the profile and enter a team-issued learner token to load a course from `https://doubleu.team/v2/`. Sign-in opens the previously selected course if it is still available, otherwise it opens a published course from the grant. Tap the course title to see your published courses and switch between them. The selected course is saved on the device.

To sign in a paired development iPhone from the Mac, use `xcrun devicectl device copy to` with the team-issued single-course token file as the source, the `appDataContainer` domain, `app.avelius.learner` as the domain identifier and `tmp/learner.jwt` as the destination. Launch the Debug build with `--import-learner-credential`. The app reads and removes the temporary file, validates access with the live API, and saves the credential in the device Keychain.

On first launch, Learn shows five fictional cases with zero completions. A signed-in learner refreshes the current publication and progress on launch. The selected lesson scrolls between the fixed course title and profile controls and a fixed progress card. The step sequence curves between alternating portraits, with the step title, patient name and duration beside each stop. The account sheet identifies the offline sample. Open an unlocked patient and choose **Preview call** to explore a scripted exchange. Tap the speaker on a patient line to hear its bundled recording. The borderless orb reads the recording’s amplitude at the current playback position. Live calls meter rendered patient audio. A display-driven pulse continues between audio samples. It is slow at rest and grows faster and larger during patient speech. The icon-only microphone, captions and End controls retain their VoiceOver names and states. New preview and live conversations open with the learner. Ending any call opens its summary immediately. A finished review places a call recap and one evidence-linked improvement below the overall rating. Each transcript turn has a speaker and timestamp on a compact card. Mara’s summary also supports timeline replay. Preview calls save each revealed turn, its elapsed time and the confirmed End locally. A fully explored original with a score of at least 50% completes the preview case. The brief reopens its latest result, and the timeline remembers the selected moment and finished retries by attempt and transcript revision. Published passes and start eligibility come from the server. Use the arrows in the progress card to switch between available lessons. The card shows the selected lesson’s title, position and completed step count.

Once connected, the app refreshes the published course while Learn is visible and on foreground entry. It backs off to eight seconds after repeated failures. A signed-in learner whose course has no publication sees a waiting screen that updates automatically when the educator publishes. Credential and network errors appear in Learn. A matching open sample brief switches to its published version and asks for confirmation. An open sample call or result stays in preview until the learner returns to Learn.

During practice, open the info button to check off published tasks. Checks stay with the current call and the reviewer scores the transcript separately. Exams start with an unknown patient, a neutral avatar and an invitation to discover their concerns in conversation.

Live calls use a one-use admission and a WebSocket to the API origin. The native audio engine streams echo-cancelled 24 kHz mono PCM continuously and meters patient playback. Each new call opens the voice-processing microphone unmuted. Reconnect restores the learner’s mute choice. Mute substitutes silence for every capture frame. End immediately mutes capture and releases the shared iOS mute once the input tap has stopped. A sustained speech onset can interrupt queued patient audio once per utterance. The relay receives a playout or cutoff receipt for each heard or interrupted turn. The API owns the provider session and review. See the [wire contract and rehearsal](../docs/frontend-backend-handoff.md).

Run the CI checks from this directory with Xcode selected.

```sh
xcrun --sdk iphoneos swiftc -typecheck -D DEBUG -target arm64-apple-ios17.0 \
  -sdk "$(xcrun --sdk iphoneos --show-sdk-path)" Avelius/*.swift
plutil -lint Avelius.xcodeproj/project.pbxproj
```

iOS 26 and later use native Liquid Glass controls. Sheets fit their content at a single height and scroll when large text or long transcripts need more space. Earlier versions use system material, and Reduce Transparency selects opaque control backgrounds. Reduce Motion keeps speech feedback visible through brightness while freezing the looping gradient and suppressing orb expansion and directional transitions.

Briefs and summaries use the system back button and interactive back gesture. Swipe down to dismiss a sheet. On the call screen, a leading-edge swipe or VoiceOver escape opens the End confirmation.
