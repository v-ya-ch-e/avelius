# Private patient media

For historical Realtime pins, Encounters opens one private Realtime WebSocket per admitted call. Its first session update contains the patient-known card, assigned voice, English input transcription and server voice activity detection. The test peer accepts this configuration over a local socket, accepts audio, then drops the connection. The transport reports an interruption without exposing the upstream message. The redacted event sequence is `session.created → session.update → session.updated → input_audio_buffer.append → close`. [OpenAI WebSocket guide](https://developers.openai.com/api/docs/guides/voice-websockets?voice-api=realtime)

## GPT-Live 1.1

The `live-en-v1/gpt-live-1.1` publication uses one server-owned Live session. Encounters sends the role card and checkpoint history once in `session.start`, requests `store=false` and uses client delegation with no tool handler. A fresh session has no synthetic opening message. The patient waits for the learner on originals and replays. The relay streams microphone samples continuously and suppresses opening output until it detects learner voice activity or receives a learner transcript. A private attachment to the same session receives reflected PCM with session-relative timestamps. Only those timestamped audio bytes are forwarded. A client never receives a provider URL or session configuration.

A contiguous PCM block has an Avelius turn ID. A gap, silence between deliveries, or the block duration limit closes that block. Its `audio_end` declares the number of samples sent. It does not establish that the caller heard them. Whole transcript fragments within the block become eligible after an exact client playout receipt. A cutoff withdraws the whole block from evidence. The relay sends a session-wide context update with an explicit null delegation ID. Microphone frames continue while that optional update is in flight. Its rejection on either provider socket leaves the call connected. Fragments spanning unavailable ranges are unassessable. Learner transcript fragments use stable application IDs and preserve repeated words. On End, Encounters stops client playback, requests closure, and drains both private connections for a bounded interval. A matching terminal session event on either connection confirms closure even after an earlier command error. An absent terminal event leaves closure unconfirmed. [Live session events](https://developers.openai.com/api/reference/resources/live/primary-websocket) · [Reflected audio](https://developers.openai.com/api/docs/guides/voice-server-controls)

## Client contract

Join issues a one-use ticket. Connect to the returned relative media path on the API origin with the `avelius.media.v2` subprotocol and an empty query string. Send `{"type":"admit","ticket":"<one-use ticket>"}` within five seconds. Wait for `{"type":"ready","epoch":1}` before sending audio. The HTTP bearer and provider credentials stay off the socket URL. An invalid admission or frame closes the socket. A new epoch resets microphone sequencing.

| Direction | Message | Meaning |
|---|---|---|
| Client | `{"type":"audio","seq":0,"pcm":"AAA="}` | Contiguous zero-based frames of base64 PCM16 little-endian mono at 24,000 Hz. At most 2,400 samples per frame. |
| Server | `{"type":"audio","turn_id":"<uuid>","offset_samples":0,"pcm":"AAA="}` | Queue audio at the stated offset from the start of this item. |
| Server | `{"type":"audio_end","turn_id":"<uuid>","samples":1}` | The response completed and the relay sent this many samples. |
| Client | `{"type":"played","turn_id":"<uuid>","samples":1}` | Report after the last source sample actually played at the device. |
| Server | `{"type":"stop","turn_id":"<uuid>"}` | Stop playback immediately and discard queued audio. |
| Client | `{"type":"cutoff","turn_id":"<uuid>","samples":0}` | Report actual played source samples on local or server-initiated interruption. |
| Server | `{"type":"caption","turn_id":"<uuid>","speaker":"patient","text":"Hello."}` | Safe final caption. Learner captions use speaker `student`. |
| Client/server | `{"type":"ping"}` / `{"type":"pong"}` | Send a heartbeat every ten seconds while the microphone is silent. |
| Server | `{"type":"state","state":"interrupted"}` or `ended` | Stop local capture and playback, then read the persisted attempt. |

The relay limits client messages to 8 KiB, upstream messages to 1 MiB and upstream buffering to eight WebSocket frames. A blocked socket write has a two-second deadline. Client inactivity expires after 30 seconds. Device clients resample capture and output themselves. Count source samples actually rendered, independently of the device sample rate or queued output. Report cutoff when muting output, changing audio routes, or interrupting. On End, stop capture and playback locally and use the idempotent HTTP End endpoint.

Use the provider's item, response and content index privately to cancel and truncate. Convert source samples to integer milliseconds, rounding down. A generated transcript or provider audio completion alone cannot substantiate patient words. An exact final playout receipt must corroborate successful generation and the transmitted sample count. An interrupted item has no assessable patient words without verified word alignment. [OpenAI interruption and truncation](https://developers.openai.com/api/docs/guides/realtime-conversations)

## Feasibility record

The loopback probe in `tests/test_media_protocol.py` uses fictional data. The OpenAI documentation describes the GA Realtime endpoint, PCM format and interruption controls. Model entitlement, assigned voices, route changes, device playback, recovery, latency and remote closure require a bounded device run with an approved project and spend limit. The loopback probe produces no timing or clinical fidelity evidence.

## Reconnection, observations and revision reads

A lost device socket has a ten-second reconnect window while the API process retains the same live upstream. Join again to obtain a new one-use admission. The new socket receives the next epoch and microphone sequence starts from zero. A lost upstream, expired window or restarted relay settles as interrupted. Use End to finish with the available evidence. A fixture call can confirm disposal of the synthetic peer. A live socket close without independent remote confirmation leaves remote closure unconfirmed.

`POST /v2/attempts/{id}/events` accepts the owning user's bearer and a single playout observation. Use the active epoch and a fresh UUID for each deliberate observation. A matching accepted retry returns 200 with `{"accepted":true}`. Reusing the ID for another payload, a stale epoch or loss of ownership of the original live relay yields 409. An unknown item or offset past transmitted audio yields 422. The HTTP and WebSocket inputs feed the same playout check.

```json
{"event_id":"7b580951-0b10-43e7-a4e4-3c694f906208","epoch":1,"type":"cutoff","turn_id":"b50b0fe5-aac2-4b48-a8ad-51855ad9b276","samples":240}
```

`GET /v2/attempts/{id}/transcript?revision=3` returns the attempt UUID, selected revision and ordered turns. Omit the revision to select the current snapshot. Revision zero has an empty turn list. Inaccessible attempts return 404, and an unavailable revision returns 409 with the current revision. Learners can read their own attempts. Scoped educators can inspect the same snapshot. The transcript contains only assessable words. An example interrupted turn follows.

```json
{"id":"b50b0fe5-aac2-4b48-a8ad-51855ad9b276","speaker":"patient","start_ms":1900,"end_ms":null,"text":"","delivery":"partial","finality":"final","interrupted":true,"verified_prefix_chars":0}
```

Encounters fences source revisions and persists a new immutable snapshot when evidence changes. Item, response, epoch, generated-completion and transmitted/played sample counts remain in private storage. Trusted transcription corrections keep the learner turn ID. Exact authored fact wording and two labelled Mara paraphrases support private disclosure observations. A matched phrase can indicate that the patient spoke the fact. Other wording can require educator inspection. The deterministic fixture cannot establish live adherence to disclosure rules.

Local fixture mode uses a fixed scripted exchange for each microphone frame and silent PCM output. Scripted fixtures exercise the normal admission, processing and evidence paths. Replay restores earlier heard turns and waits for the learner's next input.

## Device and release gate, 28 November 2026

The local TLS probe used the locked Uvicorn WebSocket server and a real TLS client with a trusted disposable CA. It exercised Origin denial, rejected URL credentials, single admission, silent PCM, a delivery-confirmed caption, and a rejected provider control frame. This verifies the network protocol with a synthetic peer. The configured server log level is warning so rejected upgrade URLs stay out of routine logs.

The relay selects the model in the private WebSocket URL and checks its returned identity before sending the card. The session update sets the voice, 24 kHz PCM in both directions, input transcription, server VAD, disabled tracing and an empty tool list. Check the provider acknowledgement before enabling audio. Server VAD announces committed learner audio. Encounters requests speech immediately on a clean turn and waits for an acknowledged trim or deletion after interrupted audio. If the playout receipt is lost during interruption it trims back to zero after one second. An unacknowledged trim fails the call closed with a partial transcript. A local test covers cancellation crossing a completed response. [Realtime client events](https://developers.openai.com/api/reference/resources/realtime/client-events) · [Realtime server events](https://developers.openai.com/api/reference/resources/realtime/server-events)

The release owner must select an entitled immutable model ID, set `OPENAI_REALTIME_MODEL` and publish with `AVELIUS_PROVIDER_CONFIG_VERSION=realtime-en-v1/<same-model-id>`. A mismatched saved version or upstream model fails admission. Check this assignment on the approved provider project before live release. [Realtime WebSocket handshake](https://developers.openai.com/api/docs/guides/voice-websockets?voice-api=realtime)

On this checkout the Xcode developer directory contains Command Line Tools. Neither `devicectl` nor `simctl` was available, and the checked integration tree supplied no runnable learner call client. The verification environment supplied no authorized Realtime key, selected model, project attestation or live-call budget. Device sessions and external model requests for this probe both numbered zero. There are no live latency or interruption percentiles. Device capture, sample conversion/playout, route changes, mute/End, English voice availability, behavior under broad questions or false premises, patient-initiated overlap and end-to-end assessment on live speech remain open. Run the bounded check on the supplied client and device with a verified project and a recorded spending limit.
