# Debrief and Studio

The local reviewer takes the objectives from the immutable attempt bundle and the final, verified prefixes from one transcript revision. It grades the authored open question, clarification and summary criteria in the fictional Mara case. A rubric edit outside those supported criteria yields a limitation. The reviewer can cite an observed skill in a partial transcript. It requires a complete exchange showing a missed opportunity to report an objective as unobserved.

A review includes a two-sentence summary, exact excerpts with application turn IDs, one result per authored objective and up to five chronological moments. For example, a question such as “What does a typical week look like for you?” supports the open-question objective. A result can link both a patient's ambiguous statement and the learner's specific follow-up. Each moment is timed from its cited turn. The validation boundary accepts only judgments, coaching and excerpts supported by the supplied rubric and exchange. [Fictional wire example](../backend/contracts/avelius_contracts/fixtures/v1/review.json)

Open a moment by reading the attempt's transcript with the review's revision and locating its turn IDs and neighbors. A 409 `revision_changed` means the client must reload detail before highlighting the exchange.

## Retry an analysis

`POST /v1/attempts/{attempt_id}/review/retry` takes an empty body. The learner owner or a case-scoped educator can retry a published attempt. Previews require educator access. A settled, usable transcript returns 202 with `{"review_status":"preparing","transcript_revision":2}`. Repeated requests converge on the same job. An available current review returns 200 and status `available`. An ineligible attempt returns 409 `review_ineligible`; an inaccessible attempt returns 404. Read the resulting review through `GET /v1/attempts/{attempt_id}`.

The worker validates callback output, then fences the write against its lease and the evaluated revision. Corrections hide superseded reviews immediately. A capped generation failure permits an explicit retry. A transcript with no assessable words yields `unavailable` and reason `no_usable_transcript`. The worker's fixture mode supports `REVIEW_FIXTURE_BEHAVIOR=invalid` and `timeout` to exercise failure and recovery. Remove the override before retrying.

## Studio attempts and coverage

A case-scoped educator requests `GET /v1/studio/cases/{case_id}/attempts?version_id={publication_id}&limit=25` for `{"items":[...],"next_cursor":null}`. Rows use the same public attempt shape as detail. Pass the opaque cursor unchanged to fetch older rows, ordered by creation time and ID. Limits are 1–100. A malformed cursor or one copied from another publication returns 422. Open the chosen row with `GET /v1/attempts/{attempt_id}`.

`GET /v1/studio/cases/{case_id}/stats?version_id={publication_id}` returns totals and one coverage row per authored objective. Both routes check the publication's immutable objectives over the authenticated Cases connection. An existing publication with zero attempts returns empty rows and zero counts. Unknown publications or inaccessible cases return 404, a learner gets 403, and a Cases outage returns 503 `cases_unavailable`. Reading the draft through Cases remains independent.

The counts exclude previews. A demonstrated and a partly demonstrated result contribute two assessable attempts. A third ended attempt with no usable transcript adds one unassessable attempt. For that objective the educator sees “Demonstrated in 1 of 2 assessable attempts.” Pending, failed and updating reviews have a separate count until current evidence is available. [Fictional stats response](../backend/contracts/avelius_contracts/fixtures/v1/stats.json)

## Path attempts

The v2 worker evaluates the objective definitions in the attempt pin against the specified transcript revision. It sends only eligible student text, confirmed delivered patient text, authored objectives and their supporting case context. An isolated Responses project uses structured output and a second evidence check. The worker validates coverage, speaker, quote spans and opportunity order. Public explanations use the pinned criterion and point back to the cited turns. Model refusal, rate limiting and processing failure have distinct processing reasons. [Responses structured output](https://developers.openai.com/api/docs/guides/structured-outputs)

### Select the assessment model

An educator bearer token can read `GET /v2/studio/assets` to discover the approved IDs and current publication default. In the live profile the response includes `"review_models":{"default":"gpt-6-luna","models":["gpt-6-luna","gpt-6.2-astra"]}`. Without a configured Responses catalogue the model list is empty and the default is null.

Use the educator's path grant to read `GET /v2/studio/paths/{path_id}/draft`, then save the full draft to the same route with PUT and its current `base_revision`. Set `"review_model":"gpt-6.2-astra"` on any practice or exam step for an explicit choice. A successful save returns the next revision and the selected ID on that step. Send `"review_model":null` to restore the default. Omission preserves an existing choice for the same step ID. A step with no explicit choice omits the field in draft responses.

Missing credentials return 401, a learner token returns 403, and an inaccessible path returns 404. An unapproved choice on save returns 422 with a field issue such as `/draft/steps/0/review_model`. If an explicit choice is removed from the catalogue after saving, preview and new publication report a readiness issue at that field. A stale base revision returns 409. Publishing the same revision again returns the existing publication. Save a new draft revision and publish it to apply a changed default to a live path. [Path API](v2-contract.md)

The published or preview assignment records the effective model in `reviewer_policy_version`, for example `communication-v2/gpt-6-luna`. The two Responses requests in each assessment use that ID. The first proposes a short recap of the conversation with exact excerpts from both speakers. The second checks it against the same transcript revision. If the prose cannot be confirmed, the review quotes a verified exchange or identifies which side was captured. A partially demonstrated or missed objective supplies a separate next step for practice and exams. Luna uses medium reasoning effort and Astra uses low. A retry or transcript correction uses the original attempt's pin. Keep historical model IDs approved for as long as their attempts may be reviewed. [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)

### Evidence and retries

Fixture mode recognizes only hand-labelled exchanges for the unchanged fictional rubric. It covers Mara's routine interview, Leyla's explanation and teach-back, and an exam. Unknown or unsupported evidence yields an unassessable objective. A full result earns one point and a partial result earns half. The percentage uses only assessable objectives. The two agreed example fractions have rating labels. An empty denominator has neither a percentage nor a label.

A material change supersedes queued observations in the same transaction as the transcript revision. The worker debounces observations by two seconds, limits them per attempt, prioritizes final review, and checks the revision and lease again after the model returns. The v2 queue is isolated from legacy workers. A retryable processing failure backs off within a four-try limit. An ended attempt's owner can retry failed feedback by posting to `/v2/attempts/{attempt_id}/review/retry` with their bearer token. The response is the current attempt and its available review, or 409 while the call remains active. Duplicate retries share one revision-specific job.

A failed path review can be retried with `POST /v2/attempts/{id}/review/retry`. The learner owner or an educator authorized for that original practice or exam path may retry after End. An educator may retry their own preview. Other educators cannot retry that preview, and learner peers cannot retry each other’s attempts. An active call returns 409. Concurrent requests reuse one final-review job for the current revision and return the same attempt detail. For example, a failed review moves to `review_status: preparing` with `review: null` until the current result is available.

Exam criteria become available after a connected call ends with `ended_by_student`. An interruption or failed start keeps the criteria private, including after a transcript correction or a review retry. When a completed exam has no heard evidence, the worker produces an unassessable result for each pinned objective. The transcript remains unavailable, the score and rating are null, and the empty-evidence review uses zero Responses requests.
