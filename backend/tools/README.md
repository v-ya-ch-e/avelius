# Team token issuer

Run the issuer from a service virtual environment. For local Compose, use `python ../tools/demo_token.py --fixture --subject participant-01 --role learner --case 00000000-0000-0000-0000-000000000001`. Use the same pseudonym to retain access on reissue. Team-only issuance uses `DEMO_PRIVATE_KEY`, a base64 raw Ed25519 private key, with the corresponding `DEMO_PUBLIC_KEY` in each API. The issuer is outside the service images. The default lifetime is 30 minutes and the limit is one hour.

For v2, repeat `--path UUID` and, for character authoring, `--character UUID` for each authorized resource. The issuer treats these separately from legacy `--case UUID` grants.
