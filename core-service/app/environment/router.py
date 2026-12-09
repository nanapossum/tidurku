from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..identity.deps import get_current_user
from ..identity.models import User
from ..integrations.client import HealthifyClient
from ..integrations.deps import get_healthify_client
from ..openapi import ERROR_RESPONSES
from .openmeteo import OpenMeteoAdapter
from .schemas import EnvironmentInsightOut
from .service import get_environment_insights, get_weather_risk


router = APIRouter(
    prefix="/api/insights/environment",
    tags=["Environment"],
    responses=ERROR_RESPONSES,
)


def get_openmeteo_adapter() -> Iterator[OpenMeteoAdapter]:
    adapter = OpenMeteoAdapter()
    try:
        yield adapter
    finally:
        adapter.close()


@router.get(
    "",
    response_model=EnvironmentInsightOut,
    summary="Lihat insight lingkungan",
    description=(
        "Menghitung korelasi suhu malam, kafein, dan durasi layar dengan skor tidur. "
        "Korelasi tidak menyatakan sebab-akibat. Risiko cuaca Healthify disertakan "
        "bila koordinat pengguna tersedia."
    ),
)
async def read_environment_insights(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    adapter: Annotated[OpenMeteoAdapter, Depends(get_openmeteo_adapter)],
    healthify: Annotated[HealthifyClient, Depends(get_healthify_client)],
) -> dict[str, object]:
    insights = get_environment_insights(db, current_user, adapter)
    insights["weather_risk"] = await get_weather_risk(current_user, healthify)
    return insights
