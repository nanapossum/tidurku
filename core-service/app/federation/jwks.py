"""Pengambilan dan cache JWKS penerbit federasi (Teduh/Healthify)."""

from __future__ import annotations

import base64
import threading
import time
from dataclasses import dataclass

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from ..config import FEDERATION_ISSUERS, issuer_base_url, settings
from ..errors import FederationError

MAX_CACHE_TTL_SECONDS = 600


def _decode_b64url(value: str) -> bytes:
    padded = value + "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def _parse_jwks(data: object) -> dict[str, Ed25519PublicKey]:
    if not isinstance(data, dict):
        raise ValueError("JWKS tidak berbentuk objek.")
    raw_keys = data.get("keys")
    if not isinstance(raw_keys, list):
        raise ValueError("JWKS tidak memiliki daftar keys.")
    parsed: dict[str, Ed25519PublicKey] = {}
    for item in raw_keys:
        if not isinstance(item, dict):
            continue
        kid = item.get("kid")
        if (
            item.get("kty") != "OKP"
            or item.get("crv") != "Ed25519"
            or item.get("alg") not in {None, "EdDSA"}
            or item.get("use") not in {None, "sig"}
            or not isinstance(kid, str)
            or not kid
            or not isinstance(item.get("x"), str)
        ):
            continue
        try:
            parsed[kid] = Ed25519PublicKey.from_public_bytes(
                _decode_b64url(item["x"])
            )
        except (ValueError, TypeError):
            continue
    if not parsed:
        raise ValueError("JWKS tidak memuat kunci Ed25519 yang valid.")
    return parsed


@dataclass
class _CacheEntry:
    fetched_at: float
    keys: dict[str, Ed25519PublicKey]


class IssuerJwksCache:
    def __init__(self) -> None:
        self._entries: dict[str, _CacheEntry] = {}
        self._lock = threading.RLock()
        self._ttl_seconds = min(
            MAX_CACHE_TTL_SECONDS,
            max(1, settings.federation_jwks_ttl_seconds),
        )

    def reset(self) -> None:
        with self._lock:
            self._entries.clear()

    def jwks_url(self, issuer: str) -> str:
        return f"{issuer_base_url(issuer)}/.well-known/jwks.json"

    def _fetch(self, issuer: str) -> dict[str, Ed25519PublicKey]:
        response = httpx.get(self.jwks_url(issuer), timeout=5.0, follow_redirects=True)
        response.raise_for_status()
        return _parse_jwks(response.json())

    def _valid_entry(self, issuer: str) -> _CacheEntry | None:
        entry = self._entries.get(issuer)
        if entry is None:
            return None
        if time.monotonic() - entry.fetched_at > self._ttl_seconds:
            return None
        return entry

    def get_key(self, issuer: str, kid: str) -> Ed25519PublicKey:
        if issuer not in FEDERATION_ISSUERS:
            raise FederationError(401, "TOKEN_INVALID", "Penerbit token tidak dikenal.")
        with self._lock:
            entry = self._valid_entry(issuer)
            if entry is not None and kid in entry.keys:
                return entry.keys[kid]

            try:
                keys = self._fetch(issuer)
            except Exception as error:  # noqa: BLE001 - semua kegagalan jadi 503
                if entry is not None:
                    if kid in entry.keys:
                        return entry.keys[kid]
                    raise FederationError(
                        401,
                        "TOKEN_INVALID",
                        "Kunci tanda tangan token tidak dikenal.",
                    ) from error
                raise FederationError(
                    503,
                    "ISSUER_UNAVAILABLE",
                    "Kunci publik penerbit sedang tidak tersedia.",
                ) from error

            self._entries[issuer] = _CacheEntry(time.monotonic(), keys)
            if kid in keys:
                return keys[kid]
            raise FederationError(
                401,
                "TOKEN_INVALID",
                "Kunci tanda tangan token tidak dikenal.",
            )

    def prime(self, issuer: str, jwks: object) -> None:
        """Khusus pengujian: isi cache dengan JWKS yang diberikan."""
        with self._lock:
            self._entries[issuer] = _CacheEntry(
                time.monotonic(),
                _parse_jwks(jwks),
            )


jwks_cache = IssuerJwksCache()
