from sqlalchemy.orm import Session

from ..identity.models import User
from .schemas import HealthifyLinkOut, TeduhLinkOut


def link_teduh_account(db: Session, user: User, teduh_user_id: str) -> TeduhLinkOut:
    user.teduh_user_id = teduh_user_id
    db.commit()
    db.refresh(user)
    return TeduhLinkOut(teduh_user_id=user.teduh_user_id, linked=True)


def unlink_teduh_account(db: Session, user: User) -> TeduhLinkOut:
    user.teduh_user_id = None
    db.commit()
    db.refresh(user)
    return TeduhLinkOut(teduh_user_id=None, linked=False)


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
    return HealthifyLinkOut(linked=True)


def unlink_healthify_account(db: Session, user: User) -> HealthifyLinkOut:
    user.healthify_token = None
    db.commit()
    return HealthifyLinkOut(linked=False)


def clear_healthify_link(db: Session, user: User) -> None:
    if user.healthify_token is None:
        return
    user.healthify_token = None
    db.commit()
    db.refresh(user)
