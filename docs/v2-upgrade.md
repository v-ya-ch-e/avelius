# Upgrade and binary rollback rehearsal

The disposable PostgreSQL test starts the Cases, Encounters and worker binaries from commit `dc364c4b4217e1d03afc0819b507afb18815acdc`. It edits a fictional Mara draft, publishes the revision, completes one reviewed encounter, holds another conversation open and stops the worker with a third review queued. The test records the prior assignment, review, evidence and revision privately in memory. [Recovery test](../backend/encounters/tests/integration/test_path_upgrade.py)

## Reproduce

Use the locked Encounters environment, Docker Compose, a local Docker daemon and the same candidate images used for the integration suite. Supply `AVELIUS_CASES_IMAGE` and `AVELIUS_ENCOUNTERS_IMAGE` to test prebuilt candidates. When omitted, this test builds the candidate from the checkout. Use `AVELIUS_ROLLBACK_SOURCE` for a separate checkout at the exact baseline commit. The test builds both prior images using its lockfiles. Repeated local rehearsals can use the prebuilt `av2-baseline-cases:dc364c4` and `av2-baseline-encounters:dc364c4` tags. CI can prepare the baseline with a second pinned checkout and a shallow candidate checkout.

```sh
cd backend/encounters
uv run --frozen pytest -q -s tests/integration/test_path_upgrade.py
```

The test allocates a unique Compose project, random loopback ports and an empty volume. It removes its own project and volume on exit. Participant tokens, provider data and dialogue belong only to this fixture.

## What the release exercises

1. With the previous API binaries serving, apply the candidate migrations using their respective service images. Check that each schema reports exactly the revision at the single head of its own history. Run the insert-only seed and reread the educator's saved edits and completed review.
2. Start compatible readers and a worker with path admissions disabled. Finish the previously active v1 call on its original fixture provider identity and complete the queued legacy review. Confirm that the historical calls contributed zero path attempts and that the new teaching path is unpublished.
3. Publish the new path and enable admissions. Start the published step, deliver synthetic audio through the path media connection, then end with the candidate worker stopped. Capture the delivered transcript revision and the pending final review identity.
4. Close new admissions. Confirm that a new start receives 503 and that the current reader still serves the recorded evidence. Restore both prior API images and the matching prior worker against the upgraded schema. Finish another legacy call. Check that the old worker leaves the path review queued, unclaimed and unchanged.
5. Restore the same candidate images, resume the path queue and retry the original start key. The result must identify one original attempt with the retained transcript and one review pinned to that revision. Reread the original v1 review and draft for exact equality. Report only image IDs, schema revisions and opaque fixture identifiers.

Binary rollback keeps additive tables and rows. Keep the predecessor's image digests, compatible credentials and manifest through the recovery window. During a rollback to the v1-only binaries, v2 evidence stays stored and requires a compatible reader for inspection. Never run schema downgrades on populated v2 history. Production activation drains connections and verifies readiness. The team runs RDS recovery rehearsals and live speech verification separately. [Release operations](backend-release.md)

The v2 starter draft uses its independently authored teaching content. Educators retain their v1 edits and publications under their original IDs. A v1 review continues to describe that original rubric and attempt.

## Fixture result

On 28 November 2026, the local rehearsal passed against PostgreSQL 17.12, baseline `dc364c4` and candidate `cff30ad`. The Cases image ID began `bca06bbed9e3`. The Encounters API and worker used `24d6750b7a00`. The schema heads were `cases_0003` and `encounters_0004`. The reviewed historical attempt was `19302ccd-6b68-4267-bb46-827775e737ee`. After restoring the candidate binaries, the worker assessed retained path attempt `f3716678-3f08-4534-961d-02c850363e3a` at transcript revision 8. The complete test took 62 seconds and made zero external provider calls.

## Candidate proof on the serving host

Before marking a release current, run `bash ./prove-api.sh ./images.env` in its staged directory. Supply the release's `prove-api.sh`, `fixture.compose.yaml`, `release_smoke.py` and the checked-in `backend/postgres/init.sql` staged as `fixture-init.sql`. The host needs Python 3, Docker Compose, both candidate images locally available and access to the pinned PostgreSQL image when it is absent. For a repository checkout the script locates the same SQL in `backend/postgres`. [Fixture manifest](../deploy/fixture.compose.yaml) · [Release proof](../deploy/prove-api.sh)

The script gives its project a unique internal network and a new PostgreSQL volume. It runs migrations and seed, starts both candidate APIs and their worker, then runs a synthetic Mara call from the candidate Encounters image. The proof checks the learner's delivered turn evidence against the current review, opens the matching educator inspection and checks the Studio count. A successful run prints the publication ID, attempt ID and transcript revision. A failed assertion or deadline fails the release gate. The cleanup trap removes the proof's containers, network and volume.
