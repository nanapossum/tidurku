from sqlalchemy.orm import Session

from ..errors import AppError
from ..identity.models import User
from .schemas import HealthifyLinkOut, TeduhLinkOut


def link_teduh_account(db: Session, user: User, teduh_user_id: str) -> TeduhLinkOut:
    teduh_user_id = teduh_user_id.strip()
    if not teduh_user_id:
        raise AppError(400, "INVALID_TEDUH_USER_ID", "Teduh User ID tidak boleh kosong.")
    user.teduh_user_id = teduh_user_id
    db.commit()
    db.refresh(user)
    return TeduhLinkOut(
        connected=True,
        teduh_user_id=user.teduh_user_id,
        message="Akun Teduh berhasil ditautkan.",
    )


def unlink_teduh_account(db: Session, user: User) -> TeduhLinkOut:
    user.teduh_user_id = None
    db.commit()
    db.refresh(user)
    return TeduhLinkOut(connected=False, message="Tautan akun Teduh diputuskan.")


def clear_teduh_link(db: Session, user: User) -> None:
    """Hapus tautan ketika Teduh menyatakan consent sudah dicabut (HTTP 403)."""
    if user.teduh_user_id is None:
        return
    user.teduh_user_id = None
    db.commit()
    db.refresh(user)


def link_healthify_account(db: Session, user: User, token: str) -> HealthifyLinkOut:
    user.healthify_token = token
    db.commit()
    return HealthifyLinkOut(
        connected=True,
        has_healthify_linked=True,
        message="Token akun Healthify berhasil disimpan.",
    )


def unlink_healthify_account(db: Session, user: User) -> HealthifyLinkOut:
    user.healthify_token = None
    db.commit()
    return HealthifyLinkOut(
        connected=False,
        has_healthify_linked=False,
        message="Tautan akun Healthify diputuskan.",
    )


def clear_healthify_link(db: Session, user: User) -> None:
    if user.healthify_token is None:
        return
    user.healthify_token = None
    db.commit()
    db.refresh(user)
