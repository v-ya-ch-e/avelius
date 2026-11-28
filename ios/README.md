# Avelius for iPhone

Open Avelius.xcodeproj in Xcode, select the Avelius scheme, choose the signing team and run on an iPhone running iOS 17 or later. Xcode resolves the pinned ElevenLabs SDK. The first screen accepts the deployed HTTPS origin and a learner token. The token is stored in the device Keychain. Open the account control on Learn to disconnect.

The iPhone requires the server to issue a private WebRTC conversation token for client ios. Verify the immutable agent, deployed voice binding and callback before the rehearsal. The native WebRTC transport handles full-duplex audio and barge-in. The app independently ends local audio, reconciles caption changes and retries backend End. Check actual delivery and interruption on the target phone.

For simulator builds use `xcodebuild -project Avelius.xcodeproj -scheme Avelius -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build`. The API origin is configured at launch.
