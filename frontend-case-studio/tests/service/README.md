# Studio service acceptance

Run against a fresh disposable Caddy, Cases, Encounters, PostgreSQL and worker stack with fixture media and assessment enabled. Follow [the local stack instructions](../../../deploy/README.md#studio-candidate). Seed Cases before starting the suite. The browser signs short-lived credentials with the local fixture issuer and provisions an isolated path for each scenario. All application reads, writes, media upgrades and transcript reads traverse the actual proxy.

From the Case Studio package directory:

```sh
STUDIO_TEST_URL=https://studio.localhost:58443 npx playwright test --config=playwright.service.config.ts
```

A containerized Chromium runner may use the disposable HTTPS alias `studio.test`. Grant the chosen origin in the Encounters fixture media configuration. The browser accepts the local stack certificate. The probe performs writes and supports only these two test hosts.

The first scenario saves and previews Mara in Studio, cancels a publish, publishes, opens a learner fixture session, repins the draft to a different character during the call, republishes, and compares the original debrief and cited turn to Studio. The second exercises a distinct teach-back rubric, difficulty override and the final exam's private criteria. Two additional authoring scenarios create a case, repair references, preserve an explicit difficulty override across a concurrent character update and reconcile lost responses to committed saves and publications. The learner driver submits synthetic PCM and acknowledges fixture playout over a WebSocket. Results report the gate and opaque proof identities. Browser traces, snapshots and retained output are disabled for this suite.
