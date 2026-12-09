"""Pengelolaan kunci tanda tangan EdDSA (Ed25519) untuk token jaminan.

Kunci privat dibaca dari ``FEDERATION_ED25519_PRIVATE_KEY``. Selama
pengembangan, bila variabel itu kosong, pasangan kunci dibuat otomatis dan
disimpan pada ``FEDERATION_KEY_FILE`` (default ``/data/federation_ed25519.pem``)
yang berada di luar repositori. Bila lokasi itu tidak dapat ditulis, kunci
sementara disimpan di memori proses.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import threading
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from ..config import settings

logger = logging.getLogger(__name__)

_LOCK = threading.RLock()


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _decode_base64(value: str) -> bytes:
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except Exception:
        return base64.b64decode(padded.encode("ascii"))


def _load_private_key(value: str) -> Ed25519PrivateKey:
    raw = value.strip()
    if not raw:
        raise ValueError("Kunci privat Ed25519 kosong.")
    # Dukungan nilai env satu baris dengan escape ``\n``.
    if "\\n" in raw:
        raw = raw.replace("\\n", "\n")
    if "BEGIN" in raw:
        key = serialization.load_pem_private_key(raw.encode("utf-8"), password=None)
    else:
        if len(raw) == 64:
            try:
                decoded = bytes.fromhex(raw)
            except ValueError:
                decoded = _decode_base64(raw)
        else:
            decoded = _decode_base64(raw)
        if b"BEGIN" in decoded:
            key = serialization.load_pem_private_key(decoded, password=None)
        else:
            if len(decoded) != 32:
                raise ValueError("Kunci privat Ed25519 harus 32 byte atau PEM.")
            key = Ed25519PrivateKey.from_private_bytes(decoded)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Kunci privat yang diberikan bukan Ed25519.")
    return key


def _public_bytes(public_key: Ed25519PublicKey) -> bytes:
    return public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )


def _thumbprint(public_key: Ed25519PublicKey) -> str:
    jwk = {"crv": "Ed25519", "kty": "OKP", "x": b64url(_public_bytes(public_key))}
    canonical = json.dumps(jwk, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return b64url(hashlib.sha256(canonical).digest())


def _public_jwk(public_key: Ed25519PublicKey, kid: str) -> dict[str, str]:
    return {
        "kty": "OKP",
        "crv": "Ed25519",
        "alg": "EdDSA",
        "use": "sig",
        "kid": kid,
        "x": b64url(_public_bytes(public_key)),
    }


def _load_previous_jwks(value: str) -> list[dict[str, object]]:
    if not value.strip():
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        logger.warning("FEDERATION_PREVIOUS_JWKS bukan JSON valid: %s", error)
        return []
    if isinstance(parsed, dict) and "keys" not in parsed and parsed.get("kty"):
        keys = [parsed]
    else:
        keys = parsed.get("keys") if isinstance(parsed, dict) else parsed
    if not isinstance(keys, list):
        return []
    result: list[dict[str, object]] = []
    for key in keys:
        if not isinstance(key, dict):
            continue
        if key.get("kty") != "OKP" or key.get("crv") != "Ed25519":
            continue
        if not isinstance(key.get("x"), str) or not isinstance(key.get("kid"), str):
            continue
        result.append(
            {
                "kty": "OKP",
                "crv": "Ed25519",
                "alg": "EdDSA",
                "use": "sig",
                "kid": key["kid"],
                "x": key["x"],
            }
        )
    return result


@dataclass(frozen=True)
class SigningKey:
    kid: str
    private_key: Ed25519PrivateKey

    @property
    def public_key(self) -> Ed25519PublicKey:
        return self.private_key.public_key()

    @property
    def public_jwk(self) -> dict[str, str]:
        return _public_jwk(self.public_key, self.kid)


class KeyManager:
    """Menyimpan kunci aktif dan kunci lama selama masa rotasi."""

    def __init__(self) -> None:
        self._signing_key: SigningKey | None = None
        self._previous_jwks: list[dict[str, object]] | None = None

    def _read_or_create_local_key(self) -> Ed25519PrivateKey:
        path = Path(settings.federation_key_file)
        try:
            if path.is_file():
                return _load_private_key(path.read_text(encoding="ascii"))
            path.parent.mkdir(parents=True, exist_ok=True)
            key = Ed25519PrivateKey.generate()
            pem = key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
            path.write_bytes(pem)
            try:
                path.chmod(0o600)
            except OSError:
                pass
            logger.warning(
                "Kunci federasi belum diatur; kunci pengembangan dibuat di %s.",
                path,
            )
            return key
        except OSError:
            logger.warning(
                "Tidak dapat memakai %s; memakai kunci Ed25519 sementara di memori.",
                path,
            )
            return Ed25519PrivateKey.generate()

    def signing_key(self) -> SigningKey:
        with _LOCK:
            if self._signing_key is not None:
                return self._signing_key
            configured = settings.federation_ed25519_private_key.strip()
            if configured:
                private_key = _load_private_key(configured)
            else:
                private_key = self._read_or_create_local_key()
            public_key = private_key.public_key()
            kid = settings.federation_key_id.strip() or f"tidurku-{_thumbprint(public_key)[:16]}"
            self._signing_key = SigningKey(kid=kid, private_key=private_key)
            return self._signing_key

    def jwks(self) -> dict[str, object]:
        with _LOCK:
            if self._previous_jwks is None:
                self._previous_jwks = _load_previous_jwks(
                    settings.federation_previous_jwks
                )
            keys: list[dict[str, object]] = [self.signing_key().public_jwk]
            current_kid = self.signing_key().kid
            keys.extend(
                key for key in self._previous_jwks if key.get("kid") != current_kid
            )
            return {"keys": keys}

    def reset(self) -> None:
        """Khusus pengujian: paksa pembacaan ulang konfigurasi kunci."""
        with _LOCK:
            self._signing_key = None
            self._previous_jwks = None


key_manager = KeyManager()


def get_active_signing_key() -> SigningKey:
    return key_manager.signing_key()


def get_public_jwks() -> dict[str, object]:
    return key_manager.jwks()
