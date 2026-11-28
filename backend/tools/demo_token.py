"""Team-run token issuer. Only the public key is installed in the APIs."""
import argparse
import base64
import os
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--subject", required=True)
    parser.add_argument("--role", required=True, choices=["learner", "educator"])
    parser.add_argument("--case", action="append", default=[], type=UUID)
    parser.add_argument("--path", action="append", default=[], type=UUID)
    parser.add_argument("--character", action="append", default=[], type=UUID)
    parser.add_argument("--minutes", type=int, default=30,
                        help="Lifetime in minutes (default 30; educator maximum 1440, learner maximum 60).")
    parser.add_argument("--fixture", action="store_true", help="Use the disposable local issuer")
    args = parser.parse_args()
    if not 1 <= len(args.subject) <= 128:
        parser.error("Provide a pseudonym of 1–128 characters.")
    max_minutes = 24 * 60 if args.role == "educator" else 60
    if not 1 <= args.minutes <= max_minutes:
        parser.error(f"The {args.role} token lifetime must be 1–{max_minutes} minutes.")
    if args.fixture:
        seed = bytes(range(32))
    else:
        encoded = os.getenv("DEMO_PRIVATE_KEY")
        if not encoded:
            parser.error("Set DEMO_PRIVATE_KEY to the team's base64 Ed25519 private key.")
        seed = base64.b64decode(encoded, validate=True)
    key = Ed25519PrivateKey.from_private_bytes(seed)
    now = datetime.now(UTC)
    print(jwt.encode({"sub": args.subject, "role": args.role, "case_ids": [str(i) for i in args.case],
                      "path_ids": [str(i) for i in args.path],
                      "character_ids": [str(i) for i in args.character],
                      "iss": os.getenv("DEMO_ISSUER", "avelius-team"),
                      "aud": os.getenv("DEMO_AUDIENCE", "avelius-api"), "iat": now,
                      "exp": now + timedelta(minutes=args.minutes)}, key, algorithm="EdDSA"))


if __name__ == "__main__":
    main()
