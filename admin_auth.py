"""
Hash e verifica delle password admin, caricamento del file credenziali.

Solo libreria standard (hashlib.scrypt). Formato di un hash:
    scrypt$<n>$<r>$<p>$<salt_b64>$<hash_b64>

Formato del file secrets/admin-credentials.env: una riga per admin
    nomeutente='scrypt$...'
Gestirlo con manage_admins.py, non a mano.
"""
import base64
import hashlib
import os
import re
import secrets
from pathlib import Path

from dotenv import dotenv_values

CREDS_PATH = Path(__file__).parent / "secrets" / "admin-credentials.env"

_N, _R, _P, _DKLEN = 2**14, 8, 1, 32
_PREFIX = "scrypt$"
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=_DKLEN)
    return "$".join([
        "scrypt", str(_N), str(_R), str(_P),
        base64.b64encode(salt).decode(), base64.b64encode(digest).decode(),
    ])


def verify_password(password: str, encoded: str) -> bool:
    try:
        algo, n, r, p, salt_b64, hash_b64 = encoded.split("$")
        if algo != "scrypt":
            return False
        expected = base64.b64decode(hash_b64)
        digest = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt_b64),
            n=int(n), r=int(r), p=int(p), dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return secrets.compare_digest(digest, expected)


def is_hash(value: str) -> bool:
    return value.startswith(_PREFIX) and value.count("$") == 5


def load_admins(path: Path | None = None) -> dict[str, str]:
    """
    Legge il file credenziali e restituisce {nomeutente: hash}.
    Solleva RuntimeError se il file manca, è vuoto o contiene password in chiaro.
    """
    path = path or CREDS_PATH
    if not path.exists():
        raise RuntimeError(
            f"File credenziali admin mancante: {path}. "
            "Crearlo con: python manage_admins.py set <utente>"
        )
    raw = dotenv_values(path, interpolate=False)
    admins: dict[str, str] = {}
    for user, value in raw.items():
        if not USERNAME_RE.match(user):
            raise RuntimeError(f"Nome utente admin non valido in {path}: {user!r}")
        if not value or not is_hash(value):
            raise RuntimeError(
                f"La riga di {user!r} in {path} non contiene un hash valido "
                "(password in chiaro o vecchio formato?). "
                "Convertire con: python manage_admins.py migrate"
            )
        admins[user] = value
    if not admins:
        raise RuntimeError(
            f"Nessun admin configurato in {path}. "
            "Aggiungerne uno con: python manage_admins.py set <utente>"
        )
    return admins
