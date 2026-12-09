from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..errors import AppError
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
    description="Menyimpan Teduh User ID setelah pengguna menyetujui consent TidurKu di aplikasi Teduh.",
)
def link_teduh(
    data: TeduhLinkIn,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> TeduhLinkOut:
    if not data.teduh_user_id:
        raise AppError(400, "INVALID_TEDUH_USER_ID", "Teduh User ID tidak boleh kosong.")
    return link_teduh_account(db, current_user, data.teduh_user_id)


@router.delete(
    "/teduh",
    response_model=TeduhLinkOut,
    response_model_exclude_none=True,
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
    description=(
        "Menyimpan access_token JWT delegasi Healthify. Menerima access_token, "
        "healthify_token, atau token; prefiks Bearer dilepas dan format tiga "
        "segmen diperiksa sebelum disimpan."
    ),
)
def link_healthify(
    data: HealthifyLinkIn,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HealthifyLinkOut:
    access_token = data.selected_token()
    segments = access_token.split(".")
    if not access_token or len(segments) != 3 or any(not segment for segment in segments):
        raise AppError(
            400,
            "INVALID_TOKEN_FORMAT",
            "Format access_token JWT Healthify tidak valid.",
        )
    return link_healthify_account(db, current_user, access_token)


@router.delete(
    "/healthify",
    response_model=HealthifyLinkOut,
    response_model_exclude_none=True,
    summary="Putuskan tautan Healthify",
    description="Menghapus token delegasi Healthify dari profil pengguna.",
)
def unlink_healthify(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HealthifyLinkOut:
    return unlink_healthify_account(db, current_user)
