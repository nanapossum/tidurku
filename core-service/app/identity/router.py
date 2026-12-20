"""Logout dilakukan klien dengan membuang token; server tidak menyimpan sesi."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..federation.email_service import send_password_reset_email
from ..openapi import ERROR_RESPONSES, PASSWORD_RESET_ERROR_RESPONSES
from ..security import create_access_token
from .deps import get_current_user
from .models import User
from .password_reset import (
    SUCCESS_MESSAGE,
    UNIFORM_RESET_MESSAGE,
    request_reset_code,
    reset_password,
)
from .schemas import (
    LoginIn,
    MessageOut,
    PasswordResetIn,
    PasswordResetRequestIn,
    RegisterIn,
    TokenOut,
    UserOut,
    UserUpdate,
)
from .service import authenticate_user, register_user, update_user

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Identity"], responses=ERROR_RESPONSES)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


def _token_response(user: User) -> TokenOut:
    token, expires_in = create_access_token(user.id)
    return TokenOut(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )


@router.post(
    "/api/auth/register",
    response_model=TokenOut,
    status_code=status.HTTP_201_CREATED,
    summary="Daftarkan akun",
    description="Membuat akun pengguna baru dan mengembalikan token akses.",
)
def register(
    data: RegisterIn,
    db: Annotated[Session, Depends(get_db)],
) -> TokenOut:
    return _token_response(register_user(db, data))


@router.post(
    "/api/auth/login",
    response_model=TokenOut,
    summary="Masuk",
    description="Memvalidasi kredensial dan mengembalikan token akses.",
)
def login(
    data: LoginIn,
    db: Annotated[Session, Depends(get_db)],
) -> TokenOut:
    return _token_response(authenticate_user(db, data))


@router.get(
    "/api/me",
    response_model=UserOut,
    summary="Lihat profil",
    description="Mengembalikan profil pengguna yang sedang terautentikasi.",
)
def read_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserOut:
    return UserOut.model_validate(current_user)


@router.patch(
    "/api/me",
    response_model=UserOut,
    summary="Perbarui profil",
    description="Memperbarui nama, usia, atau kota pengguna; email tidak dapat diubah.",
)
def patch_me(
    data: UserUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserOut:
    return UserOut.model_validate(update_user(db, current_user, data))


@router.post(
    "/api/auth/password/reset/request",
    response_model=MessageOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Minta kode reset kata sandi",
    description=(
        "Mengirim kode reset ke email terdaftar. Balasan selalu 202 dengan "
        "pesan seragam agar keberadaan akun tidak bocor. Maksimal 3 "
        "permintaan per jam per email."
    ),
    responses=PASSWORD_RESET_ERROR_RESPONSES,
)
def request_password_reset(
    data: PasswordResetRequestIn,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> MessageOut:
    result = request_reset_code(db, str(data.email), _client_ip(request))
    if result is not None:
        user, code = result
        try:
            send_password_reset_email(user, code)
        except Exception:  # noqa: BLE001 - jangan bocorkan status ke klien
            logger.exception("Gagal mengirim email reset kata sandi.")
    return MessageOut(message=UNIFORM_RESET_MESSAGE)


@router.post(
    "/api/auth/password/reset",
    response_model=MessageOut,
    summary="Atur ulang kata sandi dengan kode",
    description=(
        "Memvalidasi kode reset milik email tersebut, lalu menyimpan hash "
        "kata sandi baru. Kode salah, kedaluwarsa, atau sudah dipakai ditolak."
    ),
    responses=PASSWORD_RESET_ERROR_RESPONSES,
)
def confirm_password_reset(
    data: PasswordResetIn,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> MessageOut:
    reset_password(db, data, _client_ip(request))
    return MessageOut(message=SUCCESS_MESSAGE)
