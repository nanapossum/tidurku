"""Reset kata sandi mandiri: kode sekali pakai dan pembatas laju.

Kode reset dibuat acak, dikirim lewat email, disimpan hanya sebagai hash
SHA-256, berlaku 15 menit, dan langsung hangus setelah dipakai. Permintaan
kode maupun percobaan menebak kode dibatasi agar tidak bisa disalahgunakan.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..errors import PasswordResetError
from ..federation.rate_limit import rate_limiter
from ..security import hash_password
from .models import PasswordResetToken, User
from .schemas import PasswordResetIn

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
RESET_TTL = timedelta(minutes=15)
MAX_ATTEMPTS = 5

# Permintaan kode: maksimal 3 per jam per email dan 10 per 10 menit per IP.
REQUEST_EMAIL_LIMIT = 3
REQUEST_EMAIL_WINDOW = 3600
REQUEST_IP_LIMIT = 10
REQUEST_IP_WINDOW = 600

# Percobaan memasukkan kode: 10 per 15 menit per email/IP, ditambah batas
# 5 percobaan pada setiap kode.
ATTEMPT_EMAIL_LIMIT = 10
ATTEMPT_IP_LIMIT = 10
ATTEMPT_WINDOW = 900

UNIFORM_RESET_MESSAGE = "Jika email terdaftar, kode reset akan dikirim."
SUCCESS_MESSAGE = "Kata sandi berhasil diperbarui."
INVALID_CODE_MESSAGE = "Kode reset tidak valid atau sudah kedaluwarsa."
RATE_LIMITED_MESSAGE = "Terlalu banyak permintaan. Coba lagi nanti."


def normalize_email(value: str) -> str:
    return value.strip().lower()


def normalize_code(value: str) -> str:
    return value.strip().upper()


def reset_code_hash(code: str) -> str:
    return hashlib.sha256(normalize_code(code).encode("utf-8")).hexdigest()


def generate_reset_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def _enforce(key: str, limit: int, window_seconds: int) -> None:
    if not rate_limiter.allow(key, limit, window_seconds):
        raise PasswordResetError(429, RATE_LIMITED_MESSAGE)


def request_reset_code(
    db: Session,
    email: str,
    client_ip: str,
) -> tuple[User, str] | None:
    """Buat kode reset untuk email terdaftar.

    Mengembalikan ``None`` bila email tidak terdaftar atau batas permintaan
    tercapai. Pemanggil tetap harus membalas dengan pesan seragam agar
    keberadaan akun tidak bocor.
    """
    normalized_email = normalize_email(email)
    _enforce(f"pwreset:request:ip:{client_ip}", REQUEST_IP_LIMIT, REQUEST_IP_WINDOW)
    if not rate_limiter.allow(
        f"pwreset:request:email:{normalized_email}",
        REQUEST_EMAIL_LIMIT,
        REQUEST_EMAIL_WINDOW,
    ):
        return None

    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None:
        return None

    now = datetime.now(timezone.utc)
    # Hanya kode terbaru yang boleh berlaku.
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )

    code = ""
    code_hash = ""
    for _ in range(5):
        code = generate_reset_code()
        code_hash = reset_code_hash(code)
        exists = db.scalar(
            select(PasswordResetToken.id).where(
                PasswordResetToken.token_hash == code_hash
            )
        )
        if exists is None:
            break
    else:
        db.commit()
        return None

    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=code_hash,
            email=normalized_email,
            expires_at=now + RESET_TTL,
            attempts=0,
        )
    )
    db.commit()
    return user, code


def _invalid_code() -> PasswordResetError:
    return PasswordResetError(400, INVALID_CODE_MESSAGE)


def reset_password(db: Session, data: PasswordResetIn, client_ip: str) -> User:
    """Validasi kode dan simpan hash kata sandi baru."""
    email = normalize_email(str(data.email))
    _enforce(f"pwreset:confirm:ip:{client_ip}", ATTEMPT_IP_LIMIT, ATTEMPT_WINDOW)
    _enforce(
        f"pwreset:confirm:email:{email}",
        ATTEMPT_EMAIL_LIMIT,
        ATTEMPT_WINDOW,
    )

    row = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == reset_code_hash(data.token)
        )
    )
    now = datetime.now(timezone.utc)
    if row is None:
        raise _invalid_code()

    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if (
        row.used_at is not None
        or expires_at <= now
        or row.attempts >= MAX_ATTEMPTS
    ):
        raise _invalid_code()

    user = db.get(User, row.user_id)
    if (
        normalize_email(row.email) != email
        or user is None
        or normalize_email(user.email) != email
    ):
        row.attempts += 1
        db.commit()
        raise _invalid_code()

    user.password_hash = hash_password(data.password)
    row.used_at = now
    # Kode lain milik pengguna juga hangus setelah reset berhasil.
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    db.commit()
    db.refresh(user)
    return user
