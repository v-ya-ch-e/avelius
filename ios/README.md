# doubleU for iPhone

Use the moon and sun switch on the welcome screen or at the top right of Learn beside the profile button. The change applies immediately and is saved on this device. Dark is the initial appearance. The profile has a **Sign out** row with an exit icon.

Open Avelius.xcodeproj in Xcode, select the Avelius scheme, choose the existing signing team and run on an iPhone running iOS 17 or later. Choose **Sign in**, **Create account**, or **Try sample**. A signed-in learner can tap the course title to switch between enrolled courses, including those waiting for publication. The selected course is saved on the device.

During account creation, the eight-character, letter and digit checks update as you type or paste. A password rejected by the server shows its specific error below the field.

Open an educator’s invitation at `https://doubleu.team/join#code=<code>`, or tap the course title on Learn, choose **Join a course**, and paste the link or its code. To paste an invitation before signing in, open Learn with **Try sample**. Sign in or create an account, then choose **Enroll**. Existing members can choose **Open course**. A course awaiting its first publication shows its title and a waiting state. An unavailable invitation can be replaced from the join sheet. Opening a link during a call queues it until the call ends.

Debug and Release use `doubleu.team` by default. For a signed build against an isolated HTTPS environment, set the Xcode build setting `AVELIUS_SERVICE_HOST` to its lowercase DNS hostname, for example `learner.staging.example.test`. The value is a bare hostname. Use the same host for the invitation link and for the app build. Xcode puts it in `AveliusServiceHost` in the built `Info.plist` and expands it in both Associated Domains entries.

The registered identifier `app.avelius.learner` needs the Associated Domains capability and a corresponding provisioning profile. Set `AVELIUS_IOS_APP_ID` to the signed build's exact `application-identifier`. The configured host's `/.well-known/apple-app-site-association` needs that ID in the `applinks` rule for `/join` and in `webcredentials.apps` for domain-specific Password AutoFill. Reinstall the signed build after updating the association, then open a fictional link from Messages or Notes with the app closed and with it already open. Confirm the fragment reaches the invitation screen and test Password AutoFill with saving enabled. [Apple associated domains](https://developer.apple.com/documentation/xcode/supporting-associated-domains) · [Password AutoFill](https://developer.apple.com/documentation/security/password-autofill)

To sign in a paired development iPhone from the Mac, use `xcrun devicectl device copy to` with the team-issued single-course token file as the source, the `appDataContainer` domain, `app.avelius.learner` as the domain identifier and `tmp/learner.jwt` as the destination. Launch the Debug build with `--import-learner-credential`. The app reads and removes the temporary file, validates access with the live API, and saves the credential in the device Keychain.

Published steps use the portrait key saved in the publication. The app bundles the same [versioned portrait files](../frontend-case-studio/public/design/portraits/README.md) as Case Studio and the [classic artwork](../design/assets/README.md) used by the offline sample. A missing image uses a silhouette, and the exam keeps the patient’s identity concealed on Learn and at the start of the call.

The sample starts with five fictional cases and zero completions. A signed-in learner refreshes the current publication and progress on launch. The selected lesson scrolls between the fixed course title and profile controls and a fixed progress card. The step sequence curves between alternating portraits, with the step title, patient name and duration beside each stop. The course header identifies the offline sample. Open an unlocked patient and choose **Preview call** to explore a scripted exchange. Tap the speaker on a patient line to hear its bundled recording. The borderless orb reads the recording’s amplitude at the current playback position. Live calls meter rendered patient audio. A display-driven pulse continues between audio samples. It is slow at rest and grows faster and larger during patient speech. The icon-only microphone, captions and End controls retain their VoiceOver names and states. New preview and live conversations open with the learner. Ending any call opens its summary immediately. A finished review places a call recap and one evidence-linked improvement below the overall rating. Each transcript turn has a speaker and timestamp on a compact card. Mara’s summary also supports timeline replay. Preview calls save each revealed turn, its elapsed time and the confirmed End locally. A fully explored original with a score of at least 50% completes the preview case. The brief reopens its latest result, and the timeline remembers the selected moment and finished retries by attempt and transcript revision. Published passes and start eligibility come from the server. Use the arrows in the progress card to browse every lesson regardless of progress. Each step still requires passing all preceding steps before it can start. The card shows the selected lesson’s title, position and completed step count.

The previous and next arrows slide the lesson overview and steps horizontally between lessons. The newly selected lesson starts at the top. Reduce Motion switches between lessons immediately.

Once connected, the app refreshes the published course while Learn is visible and on foreground entry. It backs off to eight seconds after repeated failures. A signed-in learner whose course has no publication sees a waiting screen that updates automatically when the educator publishes. Credential and network errors appear in Learn. A matching open sample brief switches to its published version and asks for confirmation. An open sample call or result stays in preview until the learner returns to Learn.

During a live practice call, the info button opens the published tasks and their preliminary progress. Short notices report newly observed progress and the checklist restores the same attempt's state on reconnect. When the server finishes the call after the patient’s audible farewell, the summary opens for that attempt. The final review scores the transcript independently. Offline samples and moment replays use manual checks. Exams start with an unknown patient, a neutral avatar and an invitation to discover their concerns in conversation.

Live calls use a one-use admission and a WebSocket to the API origin. The native audio engine streams echo-cancelled 24 kHz mono PCM continuously and meters patient playback. Each new call opens the voice-processing microphone unmuted. Reconnect restores the learner’s mute choice. Mute substitutes silence for every capture frame. End immediately mutes capture and releases the shared iOS mute once the input tap has stopped. A sustained speech onset can interrupt queued patient audio once per utterance. The relay receives a playout or cutoff receipt for each heard or interrupted turn. The API owns the provider session and review. See the [wire contract and rehearsal](../docs/frontend-backend-handoff.md).

In a live call, open **Call details** and switch on **Realistic call noise**. The effect narrows the patient’s voice to a telephone band, adds quiet line hiss under speech and occasionally softens the signal. The switch fades between clear and processed audio during playback and keeps its setting across reconnects. The patient’s orb follows the speech before the effect. Delivery receipts count source samples.

Run the CI checks from this directory with Xcode selected.

```sh
xcrun --sdk iphoneos swiftc -typecheck -D DEBUG -target arm64-apple-ios17.0 \
  -sdk "$(xcrun --sdk iphoneos --show-sdk-path)" Avelius/*.swift
plutil -lint Avelius.xcodeproj/project.pbxproj Avelius/Avelius.entitlements Avelius/Info.plist
xcrun --sdk macosx swiftc verify-invite-links.swift Avelius/LearnerInviteLink.swift \
  -o /tmp/avelius-verify-invite-links
/tmp/avelius-verify-invite-links
xcrun --sdk macosx swiftc verify-phone-line.swift Avelius/PhoneLine.swift +  -o /tmp/avelius-verify-phone-line
/tmp/avelius-verify-phone-line
```

On a physical iPhone, switch the effect both ways during a patient reply. Listen for a narrow-band voice, low hiss and brief dips in clarity while the speech remains intelligible. Interrupt the patient, reconnect and end the call with the effect on. Verify that the selected mode survives reconnect and that the phone-line sound stops with the patient.

iOS 26 and later use native Liquid Glass controls. Sheets fit their content at a single height and scroll when large text or long transcripts need more space. Earlier versions use system material, and Reduce Transparency selects opaque control backgrounds. Reduce Motion keeps speech feedback visible through brightness while freezing the looping gradient and suppressing orb expansion and directional transitions.

Briefs and summaries use the system back button and interactive back gesture. Swipe down to dismiss a sheet. On the call screen, a leading-edge swipe or VoiceOver escape opens the End confirmation.
