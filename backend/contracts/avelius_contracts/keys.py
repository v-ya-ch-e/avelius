import base64
import os
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

# Public verifier for the explicitly selected local fixture issuer.
FIXTURE_PUBLIC = "A6EHv/POEL4dcN0Y50vAmWfk1jCbpQ1fHdyGZBJVMbg="


def local_http_enabled():
    return os.getenv("LOCAL_HTTP") == "1"


def public_key():
    encoded = os.getenv("DEMO_PUBLIC_KEY")
    if not encoded and local_http_enabled():
        encoded = FIXTURE_PUBLIC
    if not encoded:
        raise ValueError("Missing verification key")
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(encoded, validate=True))
