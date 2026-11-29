# Account and enrollment API

Cases owns account sessions, current course ownership and memberships. Encounters owns attempt identity and applies both current access and the attempt's existing owner and publication checks. Successful account and course responses use JSON without a wrapper other than the documented response keys. Errors use the [v2 envelope](access.md). Account, invite and private authorization traffic is HTTPS and `Cache-Control: no-store`. See the [wire types](../backend/contracts/avelius_contracts/accounts.py) and [fictional examples](../backend/contracts/avelius_contracts/fixtures/v2/accounts.json).

## Browser and native sessions

| Method and route | Request | Successful response |
|---|---|---|
| `POST /v2/auth/studio/register` | `Register` | `AccountSession` and a fresh Studio cookie |
| `POST /v2/auth/studio/login` | `Login` | `AccountSession` and a fresh Studio cookie |
| `GET /v2/auth/studio/session` | Studio cookie | `AccountSession` |
| `POST /v2/auth/studio/logout` | Studio cookie if present | 204 and cookie deletion |
| `POST /v2/auth/learner/register` | `Register` | `LearnerSession` |
| `POST /v2/auth/learner/login` | `Login` | `LearnerSession` |
| `GET /v2/auth/learner/session` | Learner bearer | `AccountSession` |
| `POST /v2/auth/learner/refresh` | `LearnerRefresh` | `LearnerSession` |
| `POST /v2/auth/learner/logout` | `LearnerLogout` | 204 |

`Register` uses `display_name`, `email` and `password`. `Login` uses `email` and `password`. Registration returns 201 and signs the account in. The endpoint determines the role. An account's internal UUID and product `subject` are stable across logins. The owner's projection is `account: {id, subject, role, display_name, email}`. The email is a case-insensitive login identifier and signup sends no email.

Registration requires at least eight Unicode code points, including a Unicode letter and a decimal digit, after NFC normalization. Clients check these requirements as users type or paste and preserve whitespace. The server enforces its 256-code-point limit and checks for common passwords. Registration failures return `422 invalid_fields` with a `/password` field message and code such as `password_length`, `password_composition` or `common_password`. Existing credentials remain valid for login.

Browser writes, including login and logout, send `X-Avelius-Studio: 1` and the exact allowed `Origin`. Case Studio uses the `strict-origin` referrer policy for those requests so WebKit preserves the Origin header and the referrer omits the page path and query. JSON request bodies use `Content-Type: application/json`. The API uses persistent `__Host-avelius_session` cookies with `Secure`, `HttpOnly`, `SameSite=Lax`, and `Path=/`. The idle lifetime defaults to 30 days and the absolute lifetime to 90 days. Active sessions receive renewed expiry when due. Login creates a fresh credential and logout revokes the current session.

Native authentication adds `access_token`, `access_expires_at` as a UTC timestamp, and `refresh_token`. Access expires after 10 minutes by default and refresh sessions use the same idle and absolute limits as Studio. Refresh submits `refresh_token` and a client-generated UUID `operation_id`. Persist the operation alongside the current refresh token before sending, and persist the new token before releasing queued requests. If the response was lost, repeat the same operation rather than generating a new operation. For 30 seconds by default, a retry may recover the still-current successor. Later or different reuse revokes the device session. Native logout accepts the refresh token even after access expiry. The Swift client keeps the access token in memory and uses device-only Keychain storage for the refresh token and pending operation.

## Courses and invitations

| Method and route | Access and request | Successful response |
|---|---|---|
| `GET /v2/studio/paths` | Educator | Existing workspace course list scoped to current ownership or explicit legacy grants |
| `POST /v2/studio/paths` | Educator, `Idempotency-Key` UUID, `{title, summary?}` | Existing saved draft projection with server-generated identity |
| `GET /v2/studio/paths/{path_id}/invite` | Course owner | `CourseInvite`, `code: null` before link creation |
| `POST /v2/studio/paths/{path_id}/invite` | Course owner, `Idempotency-Key` UUID, `{action: "create"}` or `{action: "replace"}` | `CourseInvite` with the current code |
| `POST /v2/enrollment/invites/resolve` | Optional learner bearer, `{code}` | `EnrollmentCourse` with membership state for that learner when authenticated |
| `POST /v2/enrollment/enroll` | Learner bearer, `{code}` | `EnrollmentCourse` with `enrolled: true` |
| `GET /v2/learner/courses` | Learner bearer | `{courses: EnrollmentCourse[]}` with current memberships |

`CourseInvite` contains `path_id`, `code`, and `publication_id`. `EnrollmentCourse` contains `path_id`, `title`, `publication_id`, and `enrolled`. A null `publication_id` means the course is waiting for its first publication. Use the same course ID to load live publication and progress. Joining twice leaves one membership. Code replacement atomically invalidates the old link for new enrollment and preserves existing memberships. A safe retry of a course create uses the original idempotency key and payload. A retry of a link mutation uses the same key and action. A rotated-out result must not issue a dead link as current. After an ambiguous enrollment response, refresh the learner catalogue as well as checking the invite.

A link is assembled from the canonical HTTPS origin and `/join#code=<code>`. The preview returns only the title, identity, publication readiness and the caller's membership state. Keep the code in a request body or the link fragment. Avoid logging it or sending it to analytics. The `/join` fallback lets a learner copy the code and open the configured distribution destination.

## Private authorization

Encounters sends `POST /internal/v2/auth/resolve` over private ingress with its service bearer. The request carries `credential`, `kind` (`studio`, `learner` or `legacy`), and optional `role`, `path_id`, `case_id`, `include_archive`, `write` and `allow_pending_end`. For Studio writes pass through the original Origin and Studio header. A call attempt retains its owner and publication even when a course is republished. Only recovery of End for the same authenticated attempt owner can request the pending-End exception. The reply carries `subject`, `role` and `account_id` for account callers. Archive listings request `case_ids` with `include_archive`. The caller independently verifies local attempt ownership and role-specific preview rules. An unavailable or malformed authority produces retryable 503.

For Student results, Encounters opts into `include_course_roster: true` with the course ID. The authority checks course membership or grants as usual and returns `course_roster` entries with learner `subject` and `display_name` for current active enrollments visible to the account owner. Team credentials receive an empty roster. Encounters joins this private data to attempts and sends the browser a course-specific student ID. Release Cases and Encounters together to enable results. Existing requests omit the roster option and preserve their wire format. [Student results contract](studio-contracts.md#student-results)

## Client error handling

- Invalid login uses a generic 401 `invalid_credentials`. Removed or expired sessions use 401 `unauthorized`. Native clients can refresh before prompting for sign-in. A request with both product credentials returns 401 `ambiguous_credentials`.
- Browser writes with a missing, opaque or different Origin or missing Studio header return 403 `csrf_rejected`. A valid session for the other role uses 403 `forbidden`. An inaccessible course or attempt uses 404 `not_found`. An unavailable invitation uses 404 `invite_unavailable`.
- Duplicate normalized email uses 409 `email_unavailable`. Stale drafts and conflicting idempotency state also use 409. An existing enrollment is a successful response. A pending publication is a successful course entry.
- Validation returns 422 with JSON Pointer field paths. Limits return 429 with `Retry-After`. Temporary service failures, `signup_paused` and `enrollment_paused` return 503. Existing valid sessions continue to have their authorized access when signup or enrollment pauses.
