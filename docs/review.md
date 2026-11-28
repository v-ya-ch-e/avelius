# Debrief and Studio

The local reviewer takes the objectives from the immutable attempt bundle and the final, verified prefixes from one transcript revision. It grades the authored open question, clarification and summary criteria in the fictional Mara case. A rubric edit outside those supported criteria yields a limitation. The reviewer can cite an observed skill in a partial transcript. It requires a complete exchange showing a missed opportunity to report an objective as unobserved.

A review includes a two-sentence summary, exact excerpts with application turn IDs, one result per authored objective and up to five chronological moments. For example, a question such as “What does a typical week look like for you?” supports the open-question objective. A result can link both a patient's ambiguous statement and the learner's specific follow-up. Each moment is timed from its cited turn. The validation boundary accepts only judgments, coaching and excerpts supported by the supplied rubric and exchange. [Fictional wire example](../backend/contracts/avelius_contracts/fixtures/v1/review.json)

Open a moment by reading the attempt's transcript with the review's revision and locating its turn IDs and neighbors. A 409 `revision_changed` means the client must reload detail before highlighting the exchange.
