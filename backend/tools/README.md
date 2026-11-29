# Team token issuer

Run the issuer from a service virtual environment. For local Compose, use `python ../tools/demo_token.py --fixture --subject participant-01 --role learner --path 00000000-0000-0000-0000-0000000003e8`. Use the same pseudonym to retain access on reissue. Team-only issuance uses `DEMO_PRIVATE_KEY`, a base64 raw Ed25519 private key, with the corresponding `DEMO_PUBLIC_KEY` in each API. The issuer is outside the service images. Both roles default to 30 minutes. Pass `--minutes 1440` to grant a full day of access to the selected learner path or educator workspace.

Repeat `--path UUID` and, for character authoring, `--character UUID` for each authorized resource. Use `--case UUID` for retained single-case attempt reads. [Access conventions](../../docs/access.md)
