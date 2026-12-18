"""Salted scrypt hashes. Limit concurrent memory use in the API worker."""
from hashlib import scrypt
from secrets import compare_digest, token_hex
from threading import BoundedSemaphore

from pydantic import SecretStr

_slots = BoundedSemaphore(2)


def _derive(password: SecretStr, salt: str) -> str:
    with _slots:
        return scrypt(password.get_secret_value().encode(), salt=bytes.fromhex(salt),
                      n=2**15, r=8, p=3, maxmem=64 * 1024**2, dklen=32).hex()


def hash_password(password: SecretStr) -> str:
    salt = token_hex(16)
    return f"scrypt-v1${salt}${_derive(password, salt)}"


def matches(password: SecretStr, stored: str | None) -> bool:
    # Missing and passwordless players also pay the cost of a full verification.
    salt = stored.split("$")[1] if stored else "00" * 16
    candidate = f"scrypt-v1${salt}${_derive(password, salt)}"
    return compare_digest(candidate, stored or "")
