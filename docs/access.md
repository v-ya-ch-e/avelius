# Authentication and response conventions

Each product request presents `Authorization: Bearer <signed token>`. The APIs verify Ed25519 signature, expiration, issuance time, audience (default `avelius-api`) and issuer (default `avelius-team`). The issuer assigns a stable participant pseudonym, role and separate path, character and historical case grants. Set `DEMO_PUBLIC_KEY` to the base64 raw verification key and keep `DEMO_PRIVATE_KEY` on the issuing machine. See the [signing command](../backend/tools/README.md).

Use TLS for credential-bearing requests. Disposable stacks use `LOCAL_HTTP=1` if they need HTTP. Internal Cases requests use the separate `SERVICE_TOKEN` bearer. Media admission uses a short-lived one-use ticket sent in the first WebSocket frame. Proxy deployments must supply a trusted TLS scheme. API responses set `Cache-Control: no-store`.

Invalid credentials return 401, a forbidden role 403, and missing or inaccessible objects 404. Conflicts return 409. A stale draft includes its current revision. Invalid fields return 422 with JSON Pointer paths. Rate limits return 429 with a `Retry-After` header in seconds. Transient failures return 503. Each error encloses its stable code, safe message and fields array under `error`.

```json
{"error":{"code":"stale_draft","message":"Reload the saved draft.","fields":[],"current_revision":8}}
```

The [account and enrollment API](account-api.md) adds persistent Studio cookies and learner device sessions with current course authorization. Existing scoped team bearer credentials use the compatibility rules described there.
