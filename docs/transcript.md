# Transcript and delivery

`app.reconciliation.reconcile` merges client captions, authenticated adapter turns and provider finals under application turn UUIDs. The store passes the prior rows and a sequence of source observations. Use `snapshot=True` for a complete replacement transcript. The returned ambiguity flag indicates that at least one provider entry could not be assigned to an existing turn with confidence. Native timestamps have one-second precision, so speaker, time, order and neighboring confirmed IDs constrain keyless matches.

Debrief and Studio share `public_turns`. They see chronological turns, provisional labels and the confirmed spoken part of an interrupted reply. A pending approved reply has no public text. Review uses `assessable_turns`, which slices each final turn at its verified Unicode code-point boundary. Revisions can remove evidence if corrected words cease to align with the recorded delivery.

## Append client events

The bound call owner posts `/v1/attempts/{a}/events` with their product bearer. An optional `X-Conversation-ID` must match the persisted session. Each event has a stable UUID for retry. For example, a connected SDK client might send this caption.

```json
{"events":[{"event_id":"00000000-0000-0000-0000-000000000008","type":"turn_update","at_ms":400,"data":{"source_turn_key":"question-1","update_no":1,"speaker":"student","start_ms":320,"text":"How has your week been?","interrupted":false}}]}
```

Connected and heartbeat events have empty data. A playback event carries the patient turn key, `played_through_ms` from the start of that reply, and an interruption flag. The API commits the entire batch before returning 204. It deduplicates by event ID, applies newer turn updates and reports 409 for a mismatched session or a call awaiting connection. Late transcript observations must fall within the connected interval. A 422 response leaves the batch unapplied. Retrying the original UUIDs after a 503 is safe.

## Read transcript and preview disclosures

Call owners and scoped case educators can read `GET /v1/attempts/{a}/transcript?revision=3`. The same access check enforces educator-only previews. Omit the revision to read the current transcript. For example, a confirmed learner question might return this response.

```json
{"revision":3,"turns":[{"id":"00000000-0000-0000-0000-000000000004","speaker":"student","start_ms":320,"end_ms":null,"text":"How has your week been?","finality":"final","interrupted":false,"delivery":"captured","verified_prefix_chars":23}]}
```

A stale revision returns 409 `revision_changed` with `current_revision`. Refresh attempt detail before highlighting an exchange. A transcript change invalidates old feedback in the same transaction. End schedules local finalization at the configured deadline, initially 60 seconds. A later authenticated final can improve the transcript and trigger review of its new revision.

A scoped educator reads `GET /v1/studio/previews/{a}/disclosures`. An empty preview returns `{"draft_revision":1,"events":[]}`. Each event identifies a pinned fact, state, optional triggering student and patient turn IDs, and time. A permitted event may precede playback. Revealed events require a matching confirmed phrase. Corrections retract unsupported reveals. Learners receive 403 and published or inaccessible attempts return 404.

## Accept a provider final

`POST /webhooks/elevenlabs` accepts a native `post_call_transcription` event. The provider signs the exact request bytes with the private `WEBHOOK_SECRET`. For `ElevenLabs-Signature: t=TIMESTAMP,v0=DIGEST`, DIGEST is the hexadecimal HMAC-SHA256 of the decimal timestamp, a period, and the body. The replay window is five minutes in either direction. The transcript and credentials stay out of logs. For example, the provider may deliver the following body.

```json
{"type":"post_call_transcription","event_timestamp":1795856400,"data":{"conversation_id":"fictional-bound-session","transcript":[{"role":"user","message":"How has your week been?","time_in_call_secs":0}]}}
```

Return 200 `{"accepted":true}` after commit, on duplicate delivery or for a valid unrelated conversation. An invalid signature returns 401 before JSON parsing. Malformed signed data and audio event types return 422. A dependency or storage failure returns 503 so that the sender can redeliver. A delivery with conflicting unordered content requires an authoritative conversation fetch. Only allowlisted native fields participate in reconciliation.

In fixture mode the signed `data.avelius_fixture` object may contain `{"revision":1,"turn_keys":["question-1"],"played_prefixes":[null]}`. Entries align one-for-one with the native transcript. A simulated patient prefix is explicit deterministic playback evidence for tests. The real provider configuration rejects this extension.
