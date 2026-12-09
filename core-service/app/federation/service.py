"""Logika kontrak federasi akun bersama TidurKu."""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import FEDERATION_ISSUERS, settings
from ..errors import FederationError
from ..identity.models import User
from ..security import (
    FEDERATED_PASSWORD_PLACEHOLDER,
    create_access_token,
    has_usable_password,
    hash_password,
    verify_password,
)
from .jwks import jwks_cache
from .keys import get_active_signing_key
from .models import (
    FederationJti,
    FederationLink,
    OutboundFederationConsent,
)
from .schemas import FEDERATION_AUDIENCES

_EMAIL_ADAPTER = TypeAdapter(EmailStr)


def normalize_email(value: str) -> str:
    return value.strip().lower()


def _invalid(message: str = "Token jaminan tidak valid.") -> FederationError:
    return FederationError(401, "TOKEN_INVALID", message)


def _validate_target(provider: str) -> str:
    target = provider.strip().lower()
    if target not in FEDERATION_AUDIENCES:
        raise FederationError(
            400,
            "INVALID_REQUEST",
            "Penerbit tujuan harus 'teduh' atau 'healthify'.",
            {"allowed": list(FEDERATION_AUDIENCES)},
        )
    return target


def grant_outbound_consent(db: Session, user: User, provider: str) -> str:
    target = _validate_target(provider)
    existing = db.scalar(
        select(OutboundFederationConsent).where(
            OutboundFederationConsent.user_id == user.id,
            OutboundFederationConsent.target == target,
        )
    )
    if existing is None:
        db.add(OutboundFederationConsent(user_id=user.id, target=target))
        db.commit()
    return target


def revoke_outbound_consent(db: Session, user: User, provider: str) -> bool:
    target = _validate_target(provider)
    result = db.execute(
        delete(OutboundFederationConsent).where(
            OutboundFederationConsent.user_id == user.id,
            OutboundFederationConsent.target == target,
        )
    )
    db.commit()
    return bool(result.rowcount)


def has_outbound_consent(db: Session, user: User, target: str) -> bool:
    return (
        db.scalar(
            select(OutboundFederationConsent.id).where(
                OutboundFederationConsent.user_id == user.id,
                OutboundFederationConsent.target == target,
            )
        )
        is not None
    )


def federation_status(db: Session, user: User) -> dict[str, Any]:
    consents = db.scalars(
        select(OutboundFederationConsent.target)
        .where(OutboundFederationConsent.user_id == user.id)
        .order_by(OutboundFederationConsent.target)
    ).all()
    links = db.scalars(
        select(FederationLink)
        .where(FederationLink.user_id == user.id)
        .order_by(FederationLink.issuer)
    ).all()
    return {
        "email_verified": user.email_verified_at is not None,
        "has_password": has_usable_password(user.password_hash),
        "consents": list(consents),
        "links": [
            {
                "issuer": link.issuer,
                "subject": link.subject,
                "linked_at": link.linked_at,
            }
            for link in links
        ],
    }


def unlink_federation(db: Session, user: User, provider: str | None) -> dict[str, int]:
    link_query = delete(FederationLink).where(FederationLink.user_id == user.id)
    consent_query = delete(OutboundFederationConsent).where(
        OutboundFederationConsent.user_id == user.id
    )
    if provider is not None:
        target = _validate_target(provider)
        link_query = link_query.where(FederationLink.issuer == target)
        consent_query = consent_query.where(
            OutboundFederationConsent.target == target
        )
    deleted_links = db.execute(link_query).rowcount or 0
    revoked_consents = db.execute(consent_query).rowcount or 0
    db.commit()
    return {
        "deleted_links": int(deleted_links),
        "revoked_consents": int(revoked_consents),
    }


def issue_federation_token(
    db: Session, user: User, audience: str | None
) -> tuple[str, int]:
    target = (audience or "").strip().lower()
    if target not in FEDERATION_AUDIENCES:
        raise FederationError(
            400,
            "INVALID_REQUEST",
            "Audience harus 'teduh' atau 'healthify'.",
            {"allowed": list(FEDERATION_AUDIENCES)},
        )
    if not has_outbound_consent(db, user, target):
        raise FederationError(
            403,
            "NOT_LINKED",
            "Pengguna belum menyetujui penautan ke aplikasi tujuan.",
            {"audience": target},
        )

    now = int(time.time())
    expires_in = min(120, max(1, settings.federation_token_ttl_seconds))
    payload = {
        "iss": "tidurku",
        "aud": target,
        "sub": str(user.id),
        "email": normalize_email(user.email),
        "email_verified": user.email_verified_at is not None,
        "name": user.name,
        "iat": now,
        "exp": now + expires_in,
        "jti": secrets.token_urlsafe(32),
    }
    signing_key = get_active_signing_key()
    token = jwt.encode(
        payload,
        signing_key.private_key,
        algorithm="EdDSA",
        headers={"kid": signing_key.kid, "typ": "JWT"},
    )
    return token, expires_in


@dataclass(frozen=True)
class FederationClaims:
    issuer: str
    subject: str
    audience: str
    email: str
    email_verified: bool
    name: str | None
    jti: str
    issued_at: int
    expires_at: int


def peek_federation_token(token: str) -> tuple[str, str]:
    """Ambil iss/sub tanpa memverifikasi, hanya untuk kunci rate limit per sub."""
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "EdDSA":
            raise _invalid("Algoritma token tidak diizinkan.")
        payload = jwt.decode(
            token,
            options={"verify_signature": False, "verify_aud": False},
        )
    except FederationError:
        raise
    except jwt.InvalidTokenError as error:
        raise _invalid() from error
    issuer = payload.get("iss")
    subject = payload.get("sub")
    if not isinstance(issuer, str) or not isinstance(subject, (str, int)):
        raise _invalid()
    return issuer, str(subject)


def validate_federation_token(token: str) -> FederationClaims:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as error:
        raise _invalid() from error

    if header.get("alg") != "EdDSA":
        raise _invalid("Algoritma token harus EdDSA.")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise _invalid("Header kid wajib diisi.")

    try:
        unverified = jwt.decode(
            token,
            options={"verify_signature": False, "verify_aud": False},
        )
    except jwt.InvalidTokenError as error:
        raise _invalid() from error

    issuer = unverified.get("iss")
    if issuer not in FEDERATION_ISSUERS:
        raise _invalid("Penerbit token tidak diizinkan.")

    public_key = jwks_cache.get_key(issuer, kid)
    try:
        payload = jwt.decode(
            token,
            public_key,
            algorithms=["EdDSA"],
            audience="tidurku",
            issuer=issuer,
            leeway=60,
            options={
                "require": [
                    "iss",
                    "aud",
                    "sub",
                    "email",
                    "email_verified",
                    "iat",
                    "exp",
                    "jti",
                ]
            },
        )
    except jwt.InvalidTokenError as error:
        raise _invalid() from error

    if payload.get("aud") != "tidurku":
        raise _invalid("Klaim aud harus satu nilai 'tidurku'.")

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise _invalid("Klaim sub wajib berupa teks tidak kosong.")
    email_raw = payload.get("email")
    if not isinstance(email_raw, str):
        raise _invalid("Klaim email wajib berupa teks.")
    try:
        email = str(_EMAIL_ADAPTER.validate_python(normalize_email(email_raw)))
    except ValidationError as error:
        raise _invalid("Klaim email tidak valid.") from error

    email_verified = payload.get("email_verified")
    if not isinstance(email_verified, bool):
        raise _invalid("Klaim email_verified harus boolean.")

    issued_at = payload.get("iat")
    expires_at = payload.get("exp")
    if (
        not isinstance(issued_at, int)
        or isinstance(issued_at, bool)
        or not isinstance(expires_at, int)
        or isinstance(expires_at, bool)
    ):
        raise _invalid("Klaim iat/exp tidak valid.")
    if expires_at <= issued_at or expires_at - issued_at > 120:
        raise _invalid("Masa berlaku token melebihi 120 detik.")

    jti = payload.get("jti")
    if not isinstance(jti, str) or len(jti) < 22:
        raise _invalid("Klaim jti tidak memenuhi 128 bit.")

    name = payload.get("name")
    if name is not None and not isinstance(name, str):
        name = None

    return FederationClaims(
        issuer=issuer,
        subject=subject,
        audience="tidurku",
        email=email,
        email_verified=email_verified,
        name=name.strip() if name else None,
        jti=jti,
        issued_at=issued_at,
        expires_at=expires_at,
    )


def _prune_replayed(db: Session) -> None:
    db.execute(
        delete(FederationJti).where(
            FederationJti.expires_at <= datetime.now(timezone.utc)
        )
    )


def _ensure_jti_unused(db: Session, jti: str) -> None:
    _prune_replayed(db)
    if db.scalar(select(FederationJti.id).where(FederationJti.jti == jti)) is not None:
        raise FederationError(
            401,
            "TOKEN_REPLAYED",
            "Token jaminan sudah pernah dipakai.",
        )


def _link_conflict(claims: FederationClaims) -> FederationError:
    return FederationError(
        409,
        "LINK_CONFLICT",
        "Akun lokal sudah tertaut ke identitas lain dari penerbit yang sama.",
        {"issuer": claims.issuer},
    )


def _create_federated_user(db: Session, claims: FederationClaims) -> User:
    fallback_name = claims.email.split("@", 1)[0] or "Pengguna TidurKu"
    user = User(
        name=(claims.name or fallback_name)[:80],
        email=claims.email,
        password_hash=FEDERATED_PASSWORD_PLACEHOLDER,
        age=18,
        city=None,
        email_verified_at=None,
    )
    db.add(user)
    db.flush()
    db.add(
        FederationLink(
            user_id=user.id,
            issuer=claims.issuer,
            subject=claims.subject,
        )
    )
    return user


def _resolve_user(
    db: Session,
    claims: FederationClaims,
    password: str | None,
) -> tuple[User, bool]:
    link = db.scalar(
        select(FederationLink).where(
            FederationLink.issuer == claims.issuer,
            FederationLink.subject == claims.subject,
        )
    )
    if link is not None:
        user = db.get(User, link.user_id)
        if user is None:
            raise _invalid("Tautan identitas menunjuk akun yang tidak ada.")
        return user, False

    user = db.scalar(select(User).where(User.email == claims.email))
    if user is None:
        return _create_federated_user(db, claims), True

    other_link = db.scalar(
        select(FederationLink).where(
            FederationLink.user_id == user.id,
            FederationLink.issuer == claims.issuer,
        )
    )
    if other_link is not None and other_link.subject != claims.subject:
        raise _link_conflict(claims)

    can_auto_link = (
        claims.email_verified
        and user.email_verified_at is not None
    )
    password_matches = bool(
        password
        and has_usable_password(user.password_hash)
        and verify_password(password, user.password_hash)
    )
    if not can_auto_link and not password_matches:
        raise FederationError(
            409,
            "LINK_REQUIRES_PASSWORD",
            "Akun lokal dengan email ini memerlukan kata sandi untuk ditautkan.",
        )

    try:
        db.add(
            FederationLink(
                user_id=user.id,
                issuer=claims.issuer,
                subject=claims.subject,
            )
        )
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise _link_conflict(claims) from error
    return user, False


def exchange_federation_token(
    db: Session,
    token: str,
    password: str | None = None,
) -> tuple[User, bool, bool]:
    claims = validate_federation_token(token)
    _ensure_jti_unused(db, claims.jti)

    try:
        user, created = _resolve_user(db, claims, password)
    except FederationError:
        db.rollback()
        raise

    expires_at = datetime.now(timezone.utc) + timedelta(
        seconds=max(1, settings.federation_jti_ttl_seconds)
    )
    db.add(
        FederationJti(
            issuer=claims.issuer,
            jti=claims.jti,
            expires_at=expires_at,
        )
    )
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise FederationError(
            401,
            "TOKEN_REPLAYED",
            "Token jaminan sudah pernah dipakai.",
        ) from error
    db.refresh(user)
    return user, created, True


def local_token_for_user(user: User) -> tuple[str, int]:
    return create_access_token(user.id)


def set_local_password(
    db: Session,
    user: User,
    password: str,
    current_password: str | None,
) -> None:
    try:
        size = len(password.encode("utf-8"))
    except UnicodeEncodeError as error:
        raise FederationError(
            400,
            "INVALID_REQUEST",
            "Kata sandi harus berupa teks UTF-8.",
        ) from error
    if not 8 <= size <= 72:
        raise FederationError(
            400,
            "INVALID_REQUEST",
            "Kata sandi harus berukuran 8-72 byte UTF-8.",
        )
    if has_usable_password(user.password_hash):
        if not current_password or not verify_password(
            current_password, user.password_hash
        ):
            raise FederationError(
                400,
                "INVALID_REQUEST",
                "Kata sandi saat ini tidak cocok.",
            )
    user.password_hash = hash_password(password)
    db.commit()
    db.refresh(user)
