# Legacy account migration

Cases can assign an existing course and its related permissions to an account while retaining the original course, publication, character, learner and attempt identifiers. The import creates account relationships alongside existing data. Encounters continues to index attempts and progress by their recorded subject. A mapped account authenticates with that same opaque subject after cutover.

## Inventory and review

Use the current course and character grants, archive grant records, legacy subjects, and attempt counts to prepare a reviewed mapping. In Cases, check the path IDs in `paths`, publication IDs in `path_publications`, and character IDs and original owners in `characters`. Include a character grant when the educator needs access to a character owned by another subject. Preserve archived case access as a separate explicit decision. In Encounters, count `path_attempts` by `owner_sub` and `path_id` and historical `attempts` by `owner_sub` and `case_id`. Record aggregate counts and identifiers without transcripts or case content. Review supported iPhone builds and coordinate cutover with each participant.

Match accounts to people using independent identity verification through the team. A display name and login email are unverified. If a subject could belong to several people or a course has conflicting owners, leave the unresolved entry out of the import. Its previous scoped credentials retain their grants until an approved cutover. Subjects must be globally distinct for imported accounts. Keep the approved manifest private because it contains contact addresses and access relationships.

The runbook uses this fictional manifest shape. An educator lists `owned_paths`, optional `character_grants`, and optional `archive_grants`. A learner lists `enrolled_paths` and optional `archive_grants`.

```json
{
  "version": 1,
  "mappings": [
    {
      "legacy_subject": "fictional-course-professor",
      "role": "educator",
      "display_name": "Morgan Example",
      "email": "morgan@example.invalid",
      "owned_paths": ["00000000-0000-4000-8000-000000001000"],
      "character_grants": ["00000000-0000-4000-8000-000000002000"]
    },
    {
      "legacy_subject": "fictional-course-student",
      "role": "learner",
      "display_name": "Riley Example",
      "email": "riley@example.invalid",
      "enrolled_paths": ["00000000-0000-4000-8000-000000001000"],
      "archive_grants": ["00000000-0000-4000-8000-000000003000"]
    }
  ]
}
```

## Stage and cut over

Use the Cases runtime with schema at `cases_0008` and the Cases database URL in its environment. From `backend/cases`, run a dry run and compare the counts against the reviewed inventory.

```sh
uv run python -m app.legacy_mapping /secure/approved-mappings.json
```

Stage the approved mappings in an interactive terminal. The tool prompts for a password per new account without echo. Use a secure, separately authorized handoff with each verified participant. The staged accounts reserve identity and email while legacy access remains available.

```sh
uv run python -m app.legacy_mapping /secure/approved-mappings.json --mode stage
```

Check that Cases and Encounters both have account authorization enabled and the private resolver is reachable. Verify both client entry points before running the explicit cutover on the same manifest.

```sh
AVELIUS_ACCOUNTS_ENABLED=1 uv run python -m app.legacy_mapping /secure/approved-mappings.json --mode cutover
```

Cutover creates the grants and memberships and switches all listed subjects in a single transaction. Repeating either command with the same manifest is safe. A conflicting email, identity, owner or staged manifest stops the transaction for review. Mapped legacy credentials fail after cutover. The account can read the earlier authorized publications and its own retained attempts and progress using the original subject. Verify the recorded counts, educator course access, learner progress and one retained attempt through the account-backed clients.

During a rollback retain the additive schema, keys, and compatible Cases and Encounters account authorization. Pause new registrations or enrollments with their runtime switches while retaining support for accounts and imported data. [Account API](account-api.md) · [Release operations](backend-release.md)
