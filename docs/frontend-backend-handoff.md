# Frontend and backend handoff

Case Studio and the native learner use the HTTPS origin `https://doubleu.team`. Studio needs an educator grant on the selected path and referenced characters. The iPhone accepts a credential with one or more course grants from the **Learn** profile. Without a learner grant, Learn opens the bundled five-patient offline sample. After sign-in, Learn displays the selected publication and server progress. The course title opens the list of published courses the server confirms for that credential.

If a signed-in learner sees **Waiting for publication**, open the same path in Case Studio and publish its saved draft. Seeding creates a draft. The learner path endpoint returns 404 until the first publication is available, and the foreground iPhone picks it up automatically.

| Screen | Request and behavior |
| --- | --- |
| Studio editor | Read or update `/v2/studio/paths/{path}/draft`. Send the editable document and base revision. Preserve edits on failed saves. The character catalogue under `/v2/studio/characters` supplies versioned assignments. |
| Studio publication | POST `{"draft_revision":1}` to `/publications` under the Studio path. A successful publication returns its immutable ID. |
| Learn course dropdown | Read `GET /v2/paths/{path}` for each course ID in the learner credential. Display the titles from successful published responses and omit 404s. Fetch progress for the selected course using its publication ID before applying the switch. Keep pending attempt-end retries scoped to their original course. |
| Learn and brief | GET `/v2/paths/{path}`, then GET `/v2/paths/{path}/progress?publication_id=P`. Match the ordered step IDs and publication before displaying progress. Use `completed` and `can_start` from progress. The current iPhone practice brief renders the case title, patient, briefing text, duration and objectives. A locked start returns 409 with `step_locked`. The path includes learner-safe briefs. Published exam courses and step briefs expose a neutral title, topic, name and portrait. Active and interrupted exam attempts identify the speaker as “Unknown patient”. A completed exam summary supplies the assigned name. Reconfirm the brief after a new publication. |
| Start and join | POST `/v2/attempts` with `path_id`, `step_id`, `expected_publication_id` and an Idempotency-Key. POST `/v2/attempts/{a}/join` for a one-use ticket and relative media path. The backend owns the private provider session. |
| Call and End | Connect to the returned WSS path using `avelius.media.v2`. The iPhone sends the ticket in the first frame, waits for ready, sends PCM and reads patient audio, captions and interruptions. Confirmed End stops local audio, opens the summary and retries POST `/v2/attempts/{a}/end` with `{"reason":"ended_by_student"}`. |
| Live practice tasks | Join with `?live_progress=true` and read `/v2/attempts/{a}/live-progress` during the connected call. Update by objective ID and announce positive changes. On `objectives_completed`, finish locally, cancel the queued manual End and open the current attempt summary. If the socket is lost, use attempt detail to recover persisted completion. |
| Summary and timeline | GET `/v2/attempts/{a}` and `/v2/attempts/{a}/transcript?revision=N`. Show feedback only when its transcript revision matches. Match evidence to stable turn IDs. Completed exams expose assessment and next-step feedback. |
| Replay | POST `/v2/attempts/{a}/replays` with the selected `moment_id`, `expected_revision` and a fresh Idempotency-Key. The child has its own summary and links back to its parent. A superseded checkpoint returns 409. |
| Educator inspection | Read attempts and stats under `/v2/studio/paths/{path}/steps/{step}` with the publication ID. The inspected attempt and evaluated revision must match the learner result. |

The backend owns admission, path and character grants, the publication, voice binding and grading policy. The frontend owns visible-screen polling, the audio route, playout receipts, local End, and the offline preview. The path and review poll once per second while visible and back off during outages. The iPhone sample stores its attempts locally. Learner credentials default to 30 minutes. For a full day of mobile testing, the issuer can select 1,440 minutes. Run this on the team's configured issuer machine and enter the result in Learner account.

```sh
uv run --frozen --project backend/encounters python backend/tools/demo_token.py \
  --subject ios-test-01 --role learner \
  --path 00000000-0000-0000-0000-0000000003e8 --minutes 1440
```

The issuer requires its own `DEMO_PRIVATE_KEY`. The device keeps the short-lived bearer in its Keychain.

[Versioned request and response examples](../backend/contracts/avelius_contracts/fixtures/v2/path.json) · [HTTP contract and errors](v2-contract.md) · [PCM and receipts](v2-media.md) · [Production release](backend-release.md) · [Manual verification](smoke.md)

Studio authors ordered lessons with optional public descriptions and assigns each step to a lesson. The learner displays the published lesson overview above its steps when available and uses authoritative step progress to lock the next lesson. A replay joins with the child attempt ID and restores only verified history preceding the selected learner action.
