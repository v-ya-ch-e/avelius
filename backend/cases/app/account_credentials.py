"""Account identifier and password policy."""
import re
from secrets import token_bytes
from unicodedata import category, normalize

from avelius_contracts.access import SafeError
from avelius_contracts.accounts import PASSWORD_MAXIMUM
from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

LOCAL_PART = re.compile(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*")
DOMAIN_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
COMMON_PASSWORDS = frozenset({
    "abc12345", "abc123456", "abc123456789", "administrator", "avelius", "changeme",
    "correcthorsebatterystaple", "defaultpassword",
    "iloveyou", "letmein", "password", "passwordpassword", "passwordqwerty", "qwerty",
    "qwertyuiopasdfgh", "qwertyuiopasdfghjkl", "qwertyuiopasdfghjklzxcvbnm", "qwertyqwerty",
    "qwertyuiopqwerty", "qwerty1234567890", "supersecurepassword", "thisismypassword",
    "thisisapassword", "verysecurepassword", "welcome", "welcomewelcome",
    "123456789012345", "1234567890123456", "12345678901234567890", "1234567890qwerty",
    "123456789abcdef", "123456789123456789", "abcdefghijklmnop", "abcdefghijklmnopqrstuvwxyz",
    "asdfghjkl123456", "asdfghjklasdfghjkl",
})
ARGON2_SETTINGS = dict(length=32, iterations=2, lanes=1, memory_cost=19456)
# This fixed verifier is used for absent or wrong-role accounts and has the same cost as a real verifier.
ABSENT_HASH = "$argon2id$v=19$m=19456,t=2,p=1$AAECAwQFBgcICQoLDA0ODw$fnxhOKYTNiF9cPIXlC8SQMPgjuwt8ASyFPYd7uXtxXI"


def invalid(field, message, code="invalid"):
    return SafeError(422, "invalid_fields", "Check the submitted fields.",
                     fields=[{"path": f"/{field}", "code": code, "message": message}])


def normalize_name(value: str) -> str:
    name = normalize("NFC", value.strip())
    if not 1 <= len(name) <= 160 or any(category(char) in {"Cc", "Cs"} for char in name):
        raise invalid("display_name", "Enter a name of up to 160 characters.")
    return name


def normalize_email(value: str) -> tuple[str, str]:
    display = normalize("NFC", value.strip())
    local, _, domain = display.rpartition("@")
    try:
        ascii_domain = domain.encode("idna").decode("ascii").lower()
    except UnicodeError:
        ascii_domain = ""
    if (not LOCAL_PART.fullmatch(local) or len(local) > 64 or len(local) + len(ascii_domain) > 253
            or not all(DOMAIN_LABEL.fullmatch(label) for label in ascii_domain.split("."))):
        raise invalid("email", "Enter a valid email address.")
    return display, f"{local.lower()}@{ascii_domain}"


def password_bytes(value: str) -> bytes:
    return normalize("NFC", value).encode("utf-8")


def hash_password(value: str, *, registration: bool) -> str:
    normalized = normalize("NFC", value)
    minimum = 8 if registration else 15
    if len(normalized) < minimum:
        raise invalid("password", f"Use at least {minimum} characters.", "password_length")
    if len(normalized) > PASSWORD_MAXIMUM:
        raise invalid("password", f"Use at most {PASSWORD_MAXIMUM} characters.", "password_length")
    if registration:
        categories = {category(char) for char in normalized}
        if not any(kind.startswith("L") for kind in categories) or "Nd" not in categories:
            raise invalid("password", "Use at least one letter and one digit.", "password_composition")
    canonical = re.sub(r"[^a-z0-9]", "", normalize("NFKC", value).casefold())
    simple = re.sub(r"[0-9]+$", "", canonical)
    repeated = [canonical[:size] for size in range(1, min(10, len(canonical) // 2) + 1)]
    if (canonical in COMMON_PASSWORDS or simple in COMMON_PASSWORDS
            or any(chunk * (len(canonical) // len(chunk)) == canonical for chunk in repeated)
            or len(set(normalized)) <= 2):
        raise invalid("password", "Choose a less common password.", "common_password")
    try:
        encoded = password_bytes(value)
    except UnicodeError:
        raise invalid("password", "Enter a valid password.") from None
    return Argon2id(salt=token_bytes(16), **ARGON2_SETTINGS).derive_phc_encoded(encoded)


def verify_password(value: str, encoded: str | None) -> bool:
    try:
        Argon2id.verify_phc_encoded(password_bytes(value), encoded or ABSENT_HASH)
    except (InvalidKey, UnicodeError):
        return False
    return encoded is not None
