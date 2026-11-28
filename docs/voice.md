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
    "turn_bridge_url": "https://example.invalid/internal/v1/voice/chat/completions",
    "verified_turn_bridge": false,
    "ios_transport": null
  }
}
```

The operator enables a binding only after verifying that ElevenLabs calls the Encounters custom-LLM endpoint with the three trusted binding headers described below and synthesizes its approved reply. A bounded probe must establish the actual iOS transport before setting it. The join adapter checks the remote immutable agent version, selected English voice, literal opening, authenticated custom LLM, disabled fallback LLM and client overrides, private authentication, transcription-only webhook, audio recording off and configured transcript expiry. It issues a credential only after those checks. The WebRTC response includes the conversation ID. WebSocket requests use `include_conversation_id=true` and require an explicit conversation ID in the response or signed URL. A response lacking a usable identity is ambiguous. [Conversation token](https://elevenlabs.io/docs/api-reference/conversations/get-webrtc-token) · [Signed URL](https://elevenlabs.io/docs/api-reference/conversations/get-signed-url) · [Agent settings](https://elevenlabs.io/docs/api-reference/agents/get)

The client ends the SDK session. The close worker polls the bound provider conversation for terminal status. The adapter reports an unconfirmed close while that status is unavailable. The adapter reads allowlisted native transcript fields. Provider-generated words and client timing alone cannot attest to exact playback. Live same-session resume and exact device playback attestation are unverified. [Conversation details](https://elevenlabs.io/docs/api-reference/conversations/get)

## Bounded device exercise

Keep voice demonstrations within the configured session and usage limits and use fictional speech. Record the tested private agent version, transport, voice key, device and SDK version. Confirm provider recording and expiry settings and have an educator audition each opening. Measure last student sound to first patient audio and interruption onset to last patient sound. Check interjection at a pause and during continuous speech independently. Test silence, refocus, correction, interrupted playback, caption visibility, route/background changes, mute, End and independent offline End delivery. Retain redacted timings and opaque attempt IDs. No live account, target iPhone, iOS client, private web preview or reachable authenticated turn bridge is available in this checkout. Real timing, delivery, closure and continuous-speech overlap remain unmeasured.

## Private turn controller

`POST /internal/v1/voice/turn` requires the server adapter bearer credential. The body below represents a fictional student turn.

```json
{"conversation_id":"fixture-bb9bed2c-f18b-419f-99a2-195f3e1f352a","source_turn_key":"student-2","source_revision":1,"student_text":"Did you miss any tablets this week?"}
```

A successful Reserved response contains `{"reply_text":"I missed three doses in the last seven days."}`. Under the attempt lock, the handler matches the utterance and recent heard patient words to authored approaches in that pin. The English fixture matcher recognizes the seed's approaches and a conservative set of paraphrases. It withholds a fact when alternative matches are ambiguous or the authored boundary is unsupported. The voice actor receives the selected style, a hesitation cue when appropriate, approved wording and bounded spoken history. Output outside the allowed wording falls back to the authored reply.

The pair of turn aliases is `student-2` and `student-2:reply`. A replay of the current revision and text returns the persisted approved reply. A higher source revision can update the pending reply under the same turn IDs. A superseded revision or conflicting text for the same revision returns 409 `turn_superseded`. A missing binding yields 404, an inactive call yields 409, failed adapter authentication yields 401, and invalid input yields 422. Permission is recorded before synthesis. Confirmed playback evidence subsequently establishes which permitted words were actually delivered. The binding transaction registers the opening as a pending patient turn with alias `opening` and null-trigger permissions.

## ElevenLabs custom LLM

`POST /internal/v1/voice/chat/completions` accepts the provider's streaming Chat Completions shape under the same private bearer credential. It reads only the final user message. For example, a fictional invocation has the following body.

```json
{"model":"fixture-mara","messages":[{"role":"user","content":"What is a typical week like?"}],"stream":true}
```

The invocation also requires a provider-controlled `X-Conversation-ID`, `X-Source-Turn-Key` and integer `X-Source-Revision`. They select the same turn controller as above. The endpoint returns only the approved text in a Chat Completions SSE chunk, a stop chunk and `[DONE]`. Client identity, message count, text hashes, system instructions and client-supplied extra body cannot establish a binding. The documented native body lacks the three required identity fields. A native request without trusted headers receives 422 before any turn or permission is created. The adapter checks the agent's custom-LLM header mappings. The documented reserved variable `system__conversation_id` supplies identity. An agent-turn count also exists, but the documented system-variable catalogue supplies no stable corrected-utterance key or monotonic ASR correction revision. The selected account must demonstrate both source fields surviving replay and correction before enabling real issuance. [System dynamic variables](https://elevenlabs.io/docs/eleven-agents/customization/personalization/dynamic-variables) [Custom LLM request and streaming format](https://elevenlabs.io/docs/eleven-agents/customization/llm/custom-llm)

Fixture-only tests exercise the private HTTP routes with `uv run --frozen pytest -q tests/test_voice_adapter.py tests/test_disclosure.py` from the Encounters directory.
