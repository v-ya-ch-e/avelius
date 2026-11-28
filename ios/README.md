# Avelius for iPhone

Open Avelius.xcodeproj in Xcode, select the Avelius scheme, choose the signing team and run on an iPhone running iOS 17 or later. Xcode resolves the pinned ElevenLabs SDK. The SwiftUI app opens Learn immediately and polls `https://doubleu.team/v1/learn/path`. Demo API requests omit the Authorization header.

Learn immediately shows a bundled, labeled sample path with Daniel, Leyla, Mara, Jonas and Eva. The path scrolls between two fixed Liquid Glass header items and a fixed progress card. The wordmark and profile have separate backgrounds. The account sheet identifies the offline sample. Open any patient and choose **Preview call** to explore a scripted exchange. Tap the speaker on a patient line to hear its bundled recording. The borderless orb reads the recording’s amplitude at the current playback position. Live calls meter rendered patient audio. Louder speech speeds up the gradient and increases contrast and size. Ending any call opens its summary immediately. Each transcript turn has a speaker and timestamp on a compact card. Mara’s summary also supports timeline replay. Sample interactions stay on the device and leave live progress untouched.

While these screens are visible, the app checks for a published path, backs off to eight seconds after repeated failures, and refreshes immediately on foreground entry. A matching open sample brief switches to its published version and asks for confirmation. An open sample call or result stays in preview until the learner returns to Learn.

The iPhone requires the server to issue a private WebRTC conversation token for client ios. Verify the immutable agent, deployed voice binding and callback before the rehearsal. The native WebRTC transport handles full-duplex audio and barge-in. The app independently ends local audio, reconciles caption changes and retries backend End. Check actual delivery and interruption on the target phone.

For simulator builds use `xcodebuild -project Avelius.xcodeproj -scheme Avelius -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build`.

iOS 26 and later use native Liquid Glass controls. Sheets fit their content at a single height and scroll when large text or long transcripts need more space. Earlier versions use system material, and Reduce Transparency selects opaque control backgrounds. Reduce Motion keeps speech feedback visible through brightness while freezing the looping gradient and suppressing orb expansion and directional transitions.
