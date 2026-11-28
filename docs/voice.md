# Voice provider boundary

Encounters stores the immutable publication or preview at Start. Join selects the profile from that stored bundle. It returns only a short-lived WebRTC token (web) or a signed WebSocket URL (the fixture iOS client). The provider-issued conversation ID stays on the server. Replaying a lost HTTP response uses the credential already stored for the attempt. An ambiguous provider result prevents fresh issuance for that attempt.

The fixture adapter uses `ADAPTER_MODE=fixture`. It has no external sockets, audio recordings or provider transcript store. Fixture tests inject signed post-call transcripts and explicit playback alignment. `AVELIUS_RETENTION_DAYS` defaults to 7.

## ElevenLabs configuration

Set `ADAPTER_MODE=elevenlabs`, `ELEVENLABS_API_KEY` and server-side `ELEVENLABS_BINDINGS`. The latter is a JSON map from `case UUID/draft revision` to a private provider agent and version. For example, the following value illustrates a fictional binding for the first saved revision.

```json
{
  "00000000-0000-0000-0000-000000000001/1": {
    "agent_id": "agent_fictional",
    "version_id": "agtvrsn_fictional",
    "voice_key": "mara-en-v1",
    "voice_id": "fictional_voice",
    "turn_bridge_url": "https://example.invalid/voice/chat/completions",
    "verified_turn_bridge": false,
    "ios_transport": null
  }
}
```

The operator enables a binding only after verifying that the private custom-LLM bridge passes authenticated, correctly bound turns to Encounters and synthesizes its approved reply. A bounded probe must establish the actual iOS transport before setting it. The join adapter checks the remote immutable agent version, selected English voice, literal opening, authenticated custom LLM, disabled fallback LLM and client overrides, private authentication, transcription-only webhook, audio recording off and configured transcript expiry. It issues a credential only after those checks. The WebRTC response includes the conversation ID. WebSocket requests use `include_conversation_id=true` and require an explicit conversation ID in the response or signed URL. A response lacking a usable identity is ambiguous. [Conversation token](https://elevenlabs.io/docs/api-reference/conversations/get-webrtc-token) · [Signed URL](https://elevenlabs.io/docs/api-reference/conversations/get-signed-url) · [Agent settings](https://elevenlabs.io/docs/api-reference/agents/get)

The client ends the SDK session. The close worker polls the bound provider conversation for terminal status. The adapter reports an unconfirmed close while that status is unavailable. The adapter reads allowlisted native transcript fields. Provider-generated words and client timing alone cannot attest to exact playback. Live same-session resume and exact device playback attestation are unverified. [Conversation details](https://elevenlabs.io/docs/api-reference/conversations/get)

## Bounded device exercise

Budget one three-minute web preview and one three-minute iPhone call using fictional speech. Record the tested private agent version, transport, voice key, device and SDK version. Confirm provider recording and expiry settings and have an educator audition each opening. Measure last student sound to first patient audio and interruption onset to last patient sound. Check interjection at a pause and during continuous speech independently. Test silence, refocus, correction, interrupted playback, caption visibility, route/background changes, mute, End and independent offline End delivery. Retain redacted timings and opaque attempt IDs. No live account, target iPhone, iOS client, private web preview or reachable authenticated turn bridge is available in this checkout. Real timing, delivery, closure and continuous-speech overlap remain unmeasured.
