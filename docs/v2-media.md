# Private patient media

## GPT-Live 1.1

The `live-en-v1/gpt-live-1.1` publication uses one server-owned Live session. Encounters sends the role card and checkpoint history once in `session.start`, requests `store=false` and uses client delegation with no tool handler. A fresh session has no synthetic opening message. The patient waits for the learner on originals and replays. The relay streams microphone samples continuously and suppresses opening output until it detects learner voice activity or receives a learner transcript. A private attachment to the same session receives reflected PCM with session-relative timestamps. Only those timestamped audio bytes are forwarded. A client never receives a provider URL or session configuration.

A contiguous PCM block has an Avelius turn ID. A gap, silence between deliveries, or the block duration limit closes that block. Its `audio_end` declares the number of samples sent. It does not establish that the caller heard them. Whole transcript fragments become eligible after an exact client playout receipt when their timestamped range is covered by that block and any omitted zero-valued PCM at its edges. A cutoff withdraws the whole block from evidence. The relay sends a session-wide context update with an explicit null delegation ID. Microphone frames continue while that optional update is in flight. Its rejection on either provider socket leaves the call connected. Fragments spanning unavailable ranges are unassessable. Learner transcript fragments use stable application IDs and preserve repeated words. On End, Encounters stops client playback, requests closure, and drains both private connections for a bounded interval. A matching terminal session event on either connection confirms closure even after an earlier command error. An absent terminal event leaves closure unconfirmed. [Live session events](https://developers.openai.com/api/reference/resources/live/primary-websocket) · [Reflected audio](https://developers.openai.com/api/docs/guides/voice-server-controls)

## Client contract

Join issues a one-use ticket. Connect to the returned relative media path on the API origin with the `avelius.media.v2` subprotocol and an empty query string. Send `{"type":"admit","ticket":"<one-use ticket>"}` within five seconds. Wait for `{"type":"ready","epoch":1}` before sending audio. The HTTP bearer and provider credentials stay off the socket URL. An invalid, spent or expired admission closes the socket. Invalid frames close the socket with code 1008. A new epoch resets microphone sequencing.

iOS allows up to 30 seconds for socket setup and `ready` so the relay has time to open and configure the private provider. The relay's five-second limit for receiving `admit` still applies once the WebSocket is established.

| Direction | Message | Meaning |
|---|---|---|
| Client | `{"type":"audio","seq":0,"pcm":"AAA="}` | Contiguous zero-based frames of base64 PCM16 little-endian mono at 24,000 Hz. At most 2,400 samples per frame. |
| Server | `{"type":"audio","turn_id":"<uuid>","offset_samples":0,"pcm":"AAA="}` | Queue audio at the stated offset from the start of this item. |
| Server | `{"type":"audio_end","turn_id":"<uuid>","samples":1}` | The response completed and the relay sent this many samples. |
| Client | `{"type":"played","turn_id":"<uuid>","samples":1}` | Report after the last source sample actually played at the device. |
| Server | `{"type":"stop","turn_id":"<uuid>"}` | Stop playback immediately and discard queued audio. |
| Client | `{"type":"cutoff","turn_id":"<uuid>","samples":0}` | Report actual played source samples on local or server-initiated interruption. |
| Server | `{"type":"caption","turn_id":"<uuid>","speaker":"student","text":"Hello.","start_ms":340}` | Live caption. Replace text for an existing ID. The optional start offset places the line on the attempt timeline even when it arrives late. Learner captions can precede evidence settlement. Patient captions require device playout. |
| Client/server | `{"type":"ping"}` / `{"type":"pong"}` | iOS sends a heartbeat every four seconds and treats a missing reply at the next heartbeat as a connection loss. |
| Server | `{"type":"state","state":"interrupted"}` or `ended` | Stop local capture and playback, then read the persisted attempt. |
| Server | `{"type":"state","state":"objectives_completed"}` | For an opted-in practice, stop capture and playback and open the persisted attempt summary. |

The relay limits client messages to 8 KiB, upstream messages to 1 MiB and upstream buffering to eight WebSocket frames. A blocked device write has a two-second deadline. The relay detaches the device after 15 seconds without a client frame, even if the network never delivers a close frame. Device clients resample capture and output themselves. Count source samples actually rendered, independently of the device sample rate or queued output. Report cutoff when muting output, changing audio routes, or interrupting. On End, stop capture and playback locally and use the idempotent HTTP End endpoint.

The practice-only `live_progress=true` HTTP Join option is scoped to the one-use ticket. Reissue that option on reconnect. The server sends at most one private farewell cue, waits for an acknowledged cue, identifies a fully played post-cue farewell and leaves a two-second reply window. A short farewell reply can still complete the attempt. A follow-up question, cutoff, failed cue or detach during wrap-up leaves the call to its ordinary End or interruption handling. A provider acknowledgment alone does not establish device playback. [Live server controls](https://developers.openai.com/api/docs/guides/voice-server-controls) The private cue supplies a short speakable farewell. The relay accepts a clear terminal sign-off after its own acknowledged cue.

Encounters handles a client delegation event once, even when both private sockets receive it. An empty thinking update suppresses the provider's pending acknowledgment. With a fresh delegation and a settled learner turn, the relay may send a matching private cue during quiet to help the patient express a relevant concern or ask a concrete question. A completed filler-only reply can also receive one bounded session-level cue. These cues carry patient-side guidance and never include the learner's words, grades or a fabricated tool result. A rejected cue leaves the call connected. [Live delegation](https://developers.openai.com/api/docs/guides/live-delegation)

The in-process media tests use fictional data and verify the relay contract. Verify model entitlement, assigned voices, device playback, route changes, recovery, latency and remote closure separately on a physical iPhone. Record those observations with the [manual checks](smoke.md).

## Reconnection and transcript reads

A lost device socket, including a failed write or an idle read, has a ten-second reconnect window once the relay finishes detaching and still owns the same live upstream. Join again to obtain a new one-use admission. The new socket receives the next epoch and microphone sequence starts from zero. The watchdog checks the same provider session while the device epoch changes. A failed detach, lost upstream, expired window or restarted relay settles as interrupted. The relay records a detected interruption before draining provider events. Use End to finish with the available evidence. A fixture call can confirm disposal of the synthetic peer. A live socket close without independent remote confirmation leaves remote closure unconfirmed.

An early Join can return `409 resume_pending` while the previous socket is still attached or the relay is processing its final events. After one tap on Reconnect, iOS can retry Join for up to 20 seconds when it receives this response or encounters a transient network error. The learner sees Reconnecting and can finish the call while waiting. `409 resume_unavailable` and `409 call_ended` end recovery for this attempt. Backgrounding iOS or a system audio interruption silences the device and detaches the socket so the learner can reconnect to the same attempt while the window remains open.

On confirmed End, iOS silences audio and queues remaining playback receipts before its final application `ping`. The relay processes socket messages in order. The matching `pong` confirms receipt processing before iOS posts HTTP End. If the socket fails or the bounded wait expires, iOS still posts End and retains the command for retry. The final transcript can incorporate receipts persisted after the HTTP response.

`GET /v2/attempts/{id}/transcript?revision=3` returns the attempt UUID, selected revision and ordered turns. Omit the revision to select the current snapshot. Revision zero has an empty turn list. Inaccessible attempts return 404, and an unavailable revision returns 409 with the current revision. Learners can read their own attempts. Scoped educators can inspect the same snapshot. The transcript contains only assessable words. An example interrupted turn follows.

```json
{"id":"b50b0fe5-aac2-4b48-a8ad-51855ad9b276","speaker":"patient","start_ms":1900,"end_ms":null,"text":"","delivery":"partial","finality":"final","interrupted":true,"verified_prefix_chars":0}
```

Encounters fences source revisions and persists a new immutable snapshot when evidence changes. Learner fragments are grouped using session-relative timing across pauses up to eight seconds unless intervening forwarded patient audio starts another learner turn. Live captions precede settlement. The relay briefly waits for reflected audio when it needs to resolve a boundary, then persists the assembled turn after quiet or an intervening reply. A late reflected reply can correct an earlier boundary while keeping the first turn ID. Item, response, epoch, generated-completion and transmitted/played sample counts remain in private storage. Trusted transcription corrections keep the learner turn ID. The review worker evaluates private disclosure findings against the authored conditions or uses labelled dialogue in fixture mode. [Disclosure evidence](review.md) Verified digital silence at the edge of a played block can complete alignment without adding an unavailable speech marker. Absent or nonzero audio remains uncertain.

The relay omits recognized non-speech transcription markers from new captions and saved spoken turns. It preserves stable turn IDs and keeps earlier snapshots intact. The learner's full transcript can display adjacent source turns in one card while evidence still points to the source turn.

The relay omits recognized non-speech transcription markers from new captions and saved spoken turns. It preserves stable turn IDs and keeps earlier snapshots intact. The learner's full transcript can display adjacent source turns in one card while evidence still points to the source turn.

Local fixture mode uses a fixed scripted exchange for each microphone frame and silent PCM output. Scripted fixtures exercise the normal admission, processing and evidence paths. Replay restores earlier heard turns and waits for the learner's next input.
