# Grounded review

The v2 worker evaluates the objective definitions in the attempt pin against the specified transcript revision. It sends only eligible student text, confirmed delivered patient text, authored objectives and their supporting case context. An isolated Responses project uses structured output and a second evidence check. The worker validates coverage, speaker, quote spans and opportunity order. Public explanations use the pinned criterion and point back to the cited turns. Model refusal, rate limiting and processing failure have distinct processing reasons. [Responses structured output](https://developers.openai.com/api/docs/guides/structured-outputs)

### Select the assessment model

An educator bearer token can read `GET /v2/studio/assets` to discover the approved IDs and current publication default. In the live profile the response includes `"review_models":{"default":"gpt-6-luna","models":["gpt-6-luna","gpt-6.2-astra"]}`. Without a configured Responses catalogue the model list is empty and the default is null.

Use the educator's path grant to read `GET /v2/studio/paths/{path_id}/draft`, then save the full draft to the same route with PUT and its current `base_revision`. Set `"review_model":"gpt-6.2-astra"` on any practice or exam step for an explicit choice. A successful save returns the next revision and the selected ID on that step. Send `"review_model":null` to restore the default. Omission preserves an existing choice for the same step ID. A step with no explicit choice omits the field in draft responses.

Missing credentials return 401, a learner token returns 403, and an inaccessible path returns 404. An unapproved choice on save returns 422 with a field issue such as `/draft/steps/0/review_model`. If an explicit choice is removed from the catalogue after saving, assignment review and new publication report a readiness issue at that field. A stale base revision returns 409. Publishing the same revision again returns the existing publication. Save a new draft revision and publish it to apply a changed default to a live path. [Path API](v2-contract.md)

The published assignment records the effective model in `reviewer_policy_version`, for example `communication-v2/gpt-6-luna`. The two final assessment requests use that ID and the full verified transcript of the revision. Luna uses medium reasoning effort and Astra uses low. A retry or transcript correction uses the original attempt's pin. Keep historical model IDs approved for as long as their attempts may be reviewed. [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)

Both assessments validate each judgment against the pinned objective and verified turns. Invalid citations, unsupported opportunities, missing or duplicate judgments, and disagreement become `cannot_assess` for the affected objective. A partial transcript can support demonstrated actions. A judgment that an action was missed requires a complete transcript and a verified opportunity before the learner's response. The rest of the review and recap remain available from the current revision.

Each final assessment request checks patient disclosures against the pinned knowledge, approaches and boundaries. Findings cite delivered patient words and any relevant earlier learner turn. Matching findings are available to an authorized educator for the evaluated revision. An early disclosure or a disputed possible early disclosure can make an affected opportunity unassessable. The learner's response includes the resulting objective judgment and its eligible evidence.

New publications limit the encoded patient facts and disclosure rules to 192 KiB per assigned case. An oversized draft remains editable. Publish returns 422 `invalid_draft` with a field issue such as `/draft/cases/0/facts`. For older publications above this limit, the worker gives priority to rules referenced by the rubric and withholds the affected judgment if a referenced rule cannot fit.

### Call recap and next step

The server builds the recap locally from substantive verified excerpts. It selects evidence from the evaluated transcript revision and identifies partial coverage, one-sided dialogue or unavailable dialogue. The two final provider requests cover assessment and verification. Previously approved recaps remain readable on their evaluated revision when their citations still match the saved transcript.

A partially demonstrated or missed objective supplies one next step. When none of the practice objectives can be scored, the review offers a published objective as a focus for a future attempt.

### Evidence and retries

Fixture mode recognizes only hand-labelled exchanges for the unchanged fictional rubric. It covers Mara's routine interview, Leyla's explanation and teach-back, and an exam. Unknown or unsupported evidence yields an unassessable objective. A full result earns one point and a partial result earns half. The percentage uses only assessable objectives. The two agreed example fractions have rating labels. An empty denominator has neither a percentage nor a label.

Original practice clients opt in at Join. A separate worker lane coalesces nearby evidence changes for one second and makes one structured GPT-6 Luna request with reasoning effort `none` per check. The live worker validates cited turns and stores positives while their supporting context remains current. Continuous speech does not postpone the first queued check. Appended dialogue preserves a confirmed mark and a correction can retract it. Pending live work is cleared at End. A retryable failure in final review backs off within a four-try limit. [Live progress contract](v2-contract.md) · [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)

Live checks use newly settled evidence and the disclosure rules referenced by unresolved objectives. A transient loss of provisional wording can retract a mark while settlement is pending. On End the worker gives a closing provider up to 16 seconds to drain. It starts earlier when the relay finishes that drain and reviews any late correction against the new revision. Final adjudication checks the proposed cited exchange. When both passes support the same exchange and differ only between full and half credit, the result is half credit.

Verified positive actions can use earlier learner context, such as an explanation before teach-back, or a subsequent heard patient response as confirmation. Each citation must match verified words and its position in that exchange. Two independent passes must support the same learner action. A redundant citation omitted by one pass does not erase an otherwise agreed result. Missed opportunities still require a verified earlier patient opportunity and complete evidence.

A failed path review can be retried with `POST /v2/attempts/{id}/review/retry`. The learner owner or an educator authorized for that original practice or exam path may retry after End. Learner access is restricted to their own attempts. An active call returns 409. Concurrent requests reuse one final-review job for the current revision and return the same attempt detail. For example, a failed review moves to `review_status: preparing` with `review: null` until the current result is available.

Exam criteria become available after a connected call ends with `ended_by_student`. An interruption or failed start keeps the criteria private, including after a transcript correction or a review retry. When a completed exam has no heard evidence, the worker produces an unassessable result for each pinned objective. The transcript remains unavailable, the score and rating are null, and the empty-evidence review uses zero Responses requests.
