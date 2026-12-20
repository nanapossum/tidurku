"""Endpoint federasi akun bersama dan verifikasi email TidurKu."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, Request, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..identity.models import User
from ..openapi import FEDERATION_ERROR_RESPONSES
from .deps import get_federation_user
from .email_service import (
    create_email_verification,
    send_verification_email,
    verify_email_token,
)
from .keys import get_public_jwks
from .rate_limit import enforce
from .schemas import (
    EmailVerifyIn,
    FederatedIn,
    FederatedOut,
    FederatedUserOut,
    FederationConsentIn,
    FederationLinkDeleteIn,
    FederationStatusOut,
    FederationTokenIn,
    FederationTokenOut,
    FederationUnlinkOut,
    MessageOut,
    SetPasswordIn,
)
from .service import (
    exchange_federation_token,
    federation_status,
    grant_outbound_consent,
    issue_federation_token,
    local_token_for_user,
    peek_federation_token,
    revoke_outbound_consent,
    set_local_password,
    unlink_federation,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Federation"], responses=FEDERATION_ERROR_RESPONSES)

UNIFORM_VERIFICATION_MESSAGE = (
    "Jika email belum terverifikasi, tautan verifikasi telah diproses."
)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


def _jwks_endpoint():
    return get_public_jwks()


@router.get(
    "/api/.well-known/jwks.json",
    summary="JWKS penerbit TidurKu",
    description=(
        "Menyajikan kunci publik EdDSA (Ed25519) untuk memverifikasi token "
        "jaminan yang diterbitkan TidurKu."
    ),
)
def jwks_api():
    return _jwks_endpoint()


@router.get(
    "/.well-known/jwks.json",
    summary="JWKS penerbit TidurKu (root)",
    description="Alias root untuk JWKS EdDSA TidurKu.",
)
def jwks_root():
    return _jwks_endpoint()


@router.post(
    "/api/auth/federation-token",
    response_model=FederationTokenOut,
    summary="Terbitkan token jaminan",
    description=(
        "Menerbitkan token jaminan EdDSA berumur 120 detik untuk aplikasi "
        "tujuan yang sudah disetujui pengguna."
    ),
)
def federation_token(
    data: FederationTokenIn,
    current_user: Annotated[User, Depends(get_federation_user)],
    db: Annotated[Session, Depends(get_db)],
) -> FederationTokenOut:
    token, expires_in = issue_federation_token(db, current_user, data.audience)
    return FederationTokenOut(token=token, expires_in=expires_in)


@router.post(
    "/api/auth/federated",
    response_model=FederatedOut,
    summary="Tukar token jaminan",
    description=(
        "Memvalidasi token jaminan dari Teduh/Healthify, menerapkan aturan "
        "penyambungan akun, lalu menerbitkan token masuk lokal TidurKu."
    ),
)
def federated(
    data: FederatedIn,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> FederatedOut:
    enforce(f"federated:ip:{_client_ip(request)}", 10, 60)
    issuer, subject = peek_federation_token(data.token)
    enforce(f"federated:sub:{issuer}:{subject}", 10, 60)

    user, created, linked = exchange_federation_token(
        db, data.token, data.password
    )
    access_token, expires_in = local_token_for_user(user)
    return FederatedOut(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        user=FederatedUserOut(id=user.id, email=user.email),
        created=created,
        linked=linked,
    )


@router.delete(
    "/api/auth/federation/link",
    response_model=FederationUnlinkOut,
    summary="Putuskan tautan federasi",
    description=(
        "Menghapus tautan identitas pengguna dan persetujuan keluar untuk "
        "satu penerbit, atau seluruhnya bila provider tidak diberikan."
    ),
)
def delete_federation_link(
    current_user: Annotated[User, Depends(get_federation_user)],
    db: Annotated[Session, Depends(get_db)],
    provider: Annotated[str | None, Query()] = None,
    data: Annotated[FederationLinkDeleteIn | None, Body()] = None,
) -> FederationUnlinkOut:
    selected = provider or (data.provider if data is not None else None)
    result = unlink_federation(db, current_user, selected)
    return FederationUnlinkOut(
        deleted_links=result["deleted_links"],
        revoked_consents=result["revoked_consents"],
    )


@router.get(
    "/api/auth/federation/status",
    response_model=FederationStatusOut,
    summary="Status federasi pengguna",
    description=(
        "Mengembalikan status verifikasi email, kepemilikan kata sandi, "
        "persetujuan keluar, dan tautan identitas pengguna."
    ),
)
def federation_status_endpoint(
    current_user: Annotated[User, Depends(get_federation_user)],
    db: Annotated[Session, Depends(get_db)],
) -> FederationStatusOut:
    return FederationStatusOut(**federation_status(db, current_user))


@router.post(
    "/api/auth/federation/consent",
    response_model=FederationStatusOut,
    summary="Setujui tautan ke aplikasi tujuan",
    description=(
        "Mencatat persetujuan eksplisit pengguna agar TidurKu boleh "
        "menerbitkan token jaminan untuk Teduh atau Healthify."
    ),
)
def grant_consent(
    data: FederationConsentIn,
    current_user: Annotated[User, Depends(get_federation_user)],
    db: Annotated[Session, Depends(get_db)],
) -> FederationStatusOut:
    grant_outbound_consent(db, current_user, data.provider)
    return FederationStatusOut(**federation_status(db, current_user))


@router.delete(
    "/api/auth/federation/consent",
    response_model=FederationStatusOut,
    summary="Cabut persetujuan tautan",
    description="Mencabut persetujuan keluar pengguna untuk satu aplikasi tujuan.",
)
def revoke_consent(
    current_user: Annotated[User, Depends(get_federation_user)],
    db: Annotated[Session, Depends(get_db)],
    provider: Annotated[str, Query(min_length=1, max_length=32)],
) -> FederationStatusOut:
    revoke_outbound_consent(db, current_user, provider)
    return FederationStatusOut(**federation_status(db, current_user))


@router.post(
    "/api/auth/email/verify/request",
    response_model=MessageOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Minta verifikasi email",
    description=(
        "Mengirim tautan verifikasi email. Maksimal 3 permintaan per jam per "
        "pengguna; balasan selalu 202 dengan pesan seragam."
    ),
)
def request_email_verification(
    current_user: Annotated[User, Depends(get_federation_user)],
    db: Annotated[Session, Depends(get_db)],
) -> MessageOut:
    if current_user.email_verified_at is None:
        token = create_email_verification(db, current_user)
        if token is not None:
            try:
                send_verification_email(current_user, token)
            except Exception:  # noqa: BLE001 - jangan bocorkan status ke klien
                logger.exception("Gagal mengirim email verifikasi.")
    return MessageOut(message=UNIFORM_VERIFICATION_MESSAGE)


@router.post(
    "/api/auth/email/verify",
    response_model=MessageOut,
    summary="Verifikasi email",
    description=(
        "Memvalidasi token verifikasi sekali pakai. Token salah, kedaluwarsa, "
        "sudah dipakai, atau berasal dari email lama ditolak."
    ),
)
def verify_email(
    data: EmailVerifyIn,
    db: Annotated[Session, Depends(get_db)],
) -> MessageOut:
    user = verify_email_token(db, data.token)
    return MessageOut(
        message=f"Email {user.email} berhasil diverifikasi.",
    )


@router.post(
    "/api/auth/set-password",
    response_model=MessageOut,
    summary="Atur kata sandi lokal",
    description=(
        "Membuat atau mengganti kata sandi lokal. Akun yang lahir lewat "
        "federasi dapat mengatur kata sandi pertamanya tanpa kata sandi lama."
    ),
)
def set_password(
    data: SetPasswordIn,
    current_user: Annotated[User, Depends(get_federation_user)],
    db: Annotated[Session, Depends(get_db)],
) -> MessageOut:
    set_local_password(db, current_user, data.password, data.current_password)
    return MessageOut(message="Kata sandi berhasil diperbarui.")
