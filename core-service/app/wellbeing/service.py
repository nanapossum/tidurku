import asyncio
from typing import Any

from sqlalchemy.orm import Session

from ..analysis.schemas import WeeklySummaryOut
from ..analysis.service import get_weekly_summary
from ..identity.models import User
from ..integrations.client import TeduhClient
from ..integrations.service import clear_teduh_link


async def _sleep_summary(db: Session, user: User) -> WeeklySummaryOut:
    return WeeklySummaryOut.model_validate(get_weekly_summary(db, user))


async def _teduh_personal(
    db: Session,
    user: User,
    client: TeduhClient,
) -> dict[str, Any]:
    if not user.teduh_user_id:
        return {"status": "not_configured"}

    summary = await client.get_user_wellbeing_summary(user.teduh_user_id)
    if summary.get("status") == "consent_revoked":
        # Teduh menyatakan izin sudah dicabut; bersihkan tautan lokal.
        clear_teduh_link(db, user)
    return summary


async def get_wellbeing(
    db: Session,
    user: User,
    client: TeduhClient,
) -> dict[str, Any]:
    sleep, personal, aggregate = await asyncio.gather(
        _sleep_summary(db, user),
        _teduh_personal(db, user, client),
        client.get_aggregate_wellbeing_index(),
    )
    return {
        "sleep": sleep,
        "teduh_personal": personal,
        "teduh_aggregate": aggregate,
    }
