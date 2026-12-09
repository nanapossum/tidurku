from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..identity.deps import get_current_user
from ..identity.models import User
from ..openapi import ERROR_RESPONSES
from .schemas import HealthifyLinkIn, HealthifyLinkOut, TeduhLinkIn, TeduhLinkOut
from .service import (
    link_healthify_account,
    link_teduh_account,
    unlink_healthify_account,
    unlink_teduh_account,
)


router = APIRouter(
    prefix="/api/integrations",
    tags=["Integrations"],
    responses=ERROR_RESPONSES,
)


@router.put(
    "/teduh",
    response_model=TeduhLinkOut,
    summary="Tautkan akun Teduh",
    description="Menyimpan ID pengguna Teduh agar ringkasan kesejahteraan dapat diambil.",
)
def link_teduh(
    data: TeduhLinkIn,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> TeduhLinkOut:
    return link_teduh_account(db, current_user, data.teduh_user_id)


@router.delete(
    "/teduh",
    response_model=TeduhLinkOut,
    summary="Putuskan tautan Teduh",
    description="Menghapus ID pengguna Teduh dari profil pengguna.",
)
def unlink_teduh(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> TeduhLinkOut:
    return unlink_teduh_account(db, current_user)


@router.put(
    "/healthify",
    response_model=HealthifyLinkOut,
    summary="Tautkan akun Healthify",
    description="Menyimpan token delegasi Healthify untuk data personal akun ini.",
)
def link_healthify(
    data: HealthifyLinkIn,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HealthifyLinkOut:
    return link_healthify_account(db, current_user, data.selected_token())


@router.delete(
    "/healthify",
    response_model=HealthifyLinkOut,
    summary="Putuskan tautan Healthify",
    description="Menghapus token delegasi Healthify dari profil pengguna.",
)
def unlink_healthify(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HealthifyLinkOut:
    return unlink_healthify_account(db, current_user)
