# Private patient media

Encounters opens one private Realtime WebSocket per admitted call. Its first session update contains the patient-known card, assigned voice, English input transcription and server voice activity detection. The test peer accepts this configuration over a local socket, accepts audio, then drops the connection. The transport reports an interruption without exposing the upstream message. The redacted event sequence is `session.created → session.update → session.updated → response.create → input_audio_buffer.append → close`. [OpenAI WebSocket guide](https://developers.openai.com/api/docs/guides/voice-websockets?voice-api=realtime)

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
