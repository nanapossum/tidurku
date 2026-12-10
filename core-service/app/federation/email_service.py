"""Verifikasi email: token sekali pakai, hash SHA-256, dan pengiriman email."""

from __future__ import annotations

import hashlib
import logging
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import quote

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..config import settings
from ..errors import FederationError
from ..identity.models import User
from .models import EmailVerification

logger = logging.getLogger(__name__)

VERIFICATION_TTL = timedelta(hours=24)
MAX_ATTEMPTS = 5
MAX_REQUESTS_PER_HOUR = 3


def normalize_email(value: str) -> str:
    return value.strip().lower()


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verification_link(token: str) -> str:
    base = settings.frontend_base_url.rstrip("/")
    return f"{base}/verify-email?token={quote(token)}"


def create_email_verification(db: Session, user: User) -> str | None:
    """Buat token baru. Kembalikan None bila batas 3/jam tercapai."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=1)
    recent = db.scalar(
        select(func.count(EmailVerification.id)).where(
            EmailVerification.user_id == user.id,
            EmailVerification.created_at >= cutoff,
        )
    )
    if (recent or 0) >= MAX_REQUESTS_PER_HOUR:
        return None

    token = secrets.token_urlsafe(32)
    db.add(
        EmailVerification(
            user_id=user.id,
            token_hash=token_hash(token),
            email=normalize_email(user.email),
            expires_at=datetime.now(timezone.utc) + VERIFICATION_TTL,
            attempts=0,
        )
    )
    db.commit()
    return token


def _send_email(to: str, subject: str, text: str) -> bool:
    """Kirim lewat Resend/SMTP. Kembalikan True bila salah satu berhasil."""
    if settings.resend_api_key.strip():
        try:
            response = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {settings.resend_api_key.strip()}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": settings.email_from,
                    "to": [to],
                    "subject": subject,
                    "text": text,
                },
                timeout=10.0,
            )
            response.raise_for_status()
            return True
        except Exception:  # noqa: BLE001 - verifikasi tidak boleh menggagalkan request
            logger.exception("Pengiriman email lewat Resend gagal.")

    if settings.smtp_host.strip():
        try:
            message = EmailMessage()
            message["From"] = settings.email_from
            message["To"] = to
            message["Subject"] = subject
            message.set_content(text)
            context = ssl.create_default_context()
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
                if settings.smtp_use_tls:
                    smtp.starttls(context=context)
                if settings.smtp_username:
                    smtp.login(settings.smtp_username, settings.smtp_password)
                smtp.send_message(message)
            return True
        except Exception:  # noqa: BLE001
            logger.exception("Pengiriman email lewat SMTP gagal.")

    return False


def send_verification_email(user: User, token: str) -> None:
    link = verification_link(token)
    subject = "Verifikasi email TidurKu"
    text = (
        f"Halo {user.name},\n\n"
        "Klik tautan berikut untuk memverifikasi email akun TidurKu kamu:\n"
        f"{link}\n\n"
        "Bila tautan tidak bisa dibuka, tempel kode verifikasi berikut di "
        "aplikasi TidurKu pada bagian \"Punya kode verifikasi?\":\n"
        f"{token}\n\n"
        "Kode berlaku 24 jam dan hanya dapat dipakai sekali.\n"
        "Abaikan email ini bila kamu tidak meminta verifikasi."
    )

    if _send_email(user.email, subject, text):
        return

    if not settings.is_production:
        # Hanya mode pengembangan: tautan/token boleh tercetak agar bisa diuji
        # tanpa penyedia email. Jangan pernah mencetak token di produksi.
        logger.info("Tautan verifikasi email TidurKu: %s", link)
        logger.info("Token verifikasi email TidurKu (dev): %s", token)
    else:
        logger.warning(
            "Penyedia email belum dikonfigurasi; email verifikasi tidak terkirim."
        )


def send_password_reset_email(user: User, code: str) -> None:
    subject = "Kode reset kata sandi TidurKu"
    text = (
        f"Halo {user.name},\n\n"
        "Kami menerima permintaan untuk mengatur ulang kata sandi akun "
        "TidurKu kamu. Tempel kode reset berikut di aplikasi TidurKu:\n\n"
        f"{code}\n\n"
        "Kode berlaku 15 menit dan hanya dapat dipakai sekali.\n"
        "Abaikan email ini bila kamu tidak meminta reset kata sandi."
    )

    if _send_email(user.email, subject, text):
        return

    if not settings.is_production:
        logger.warning(
            "Kode reset kata sandi TidurKu (dev) untuk %s: %s",
            user.email,
            code,
        )
    else:
        logger.warning(
            "Penyedia email belum dikonfigurasi; email reset kata sandi "
            "tidak terkirim."
        )


def _fail() -> FederationError:
    return FederationError(
        400,
        "VERIFICATION_INVALID",
        "Token verifikasi tidak valid atau sudah kedaluwarsa.",
    )


def verify_email_token(db: Session, token: str) -> User:
    token = token.strip()
    if not token:
        raise _fail()

    row = db.scalar(
        select(EmailVerification).where(
            EmailVerification.token_hash == token_hash(token)
        )
    )
    if row is None:
        raise _fail()

    now = datetime.now(timezone.utc)
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if row.used_at is not None or expires_at <= now or row.attempts >= MAX_ATTEMPTS:
        raise _fail()

    user = db.get(User, row.user_id)
    if user is None or normalize_email(user.email) != normalize_email(row.email):
        row.attempts += 1
        db.commit()
        raise _fail()

    row.used_at = now
    user.email_verified_at = now
    db.execute(
        update(EmailVerification)
        .where(
            EmailVerification.user_id == user.id,
            EmailVerification.used_at.is_(None),
        )
        .values(used_at=now)
    )
    db.commit()
    db.refresh(user)
    return user
