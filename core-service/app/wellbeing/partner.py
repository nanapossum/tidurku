from datetime import date
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..errors import AppError
from ..identity.models import User
from ..openapi import ERROR_RESPONSES
from ..public.deps import require_api_key
from ..tracking import repository
from .service import sleep_summary


class PartnerSessionOut(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
    date: date
    duration_hours: float
    quality: int | None
    score: int | None


class PartnerSleepSummaryOut(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
    user_id: str
    name: str
    city: str | None
    latest_sleep_score: int | None
    average_duration_hours_7d: float | None = Field(alias="averageDurationHours7d")
    goal_hours: float
    latest_session: PartnerSessionOut | None


router = APIRouter(prefix="/api/partner/users", tags=["Partner"], responses=ERROR_RESPONSES)


@router.get(
    "/{user_id}/sleep-summary",
    response_model=PartnerSleepSummaryOut,
    summary="Bagikan ringkasan tidur ke partner",
    description="Ringkasan tidur per pengguna, hanya tersedia dengan API key dan consent aktif.",
)
def read_partner_sleep_summary(
    user_id: str,
    _api_key_group: Annotated[str, Depends(require_api_key)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, object]:
    user = db.get(User, user_id)
    if user is None:
        raise AppError(404, "NOT_FOUND", "Pengguna tidak ditemukan.")
    if not user.share_sleep_data:
        raise AppError(
            403,
            "CONSENT_REVOKED",
            "Pengguna tidak mengizinkan berbagi data tidur.",
        )

    summary = sleep_summary(db, user)
    latest_sessions = repository.list_by_wake_date(db, user.id, None, None, limit=1)
    latest_session = None
    if latest_sessions:
        session = latest_sessions[0]
        duration_hours = (session.end_at - session.start_at).total_seconds() / 3600
        latest_session = {
            "date": session.end_at.astimezone(ZoneInfo(settings.timezone)).date(),
            "durationHours": round(duration_hours, 2),
            "quality": session.quality,
            "score": summary["latestSleepScore"],
        }
    return {
        "userId": user.id,
        "name": user.name,
        "city": user.city,
        "latestSleepScore": summary["latestSleepScore"],
        "averageDurationHours7d": summary["averageDurationHours7d"],
        "goalHours": summary["goalHours"],
        "latestSession": latest_session,
    }
