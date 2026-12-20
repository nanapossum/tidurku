from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..identity.deps import get_current_user
from ..identity.models import User
from ..integrations.client import HealthifyClient, TeduhClient
from ..integrations.deps import get_healthify_client, get_teduh_client
from ..openapi import ERROR_RESPONSES
from .schemas import WellbeingOut
from .service import get_wellbeing


router = APIRouter(tags=["Integrations"], responses=ERROR_RESPONSES)


@router.get(
    "/api/wellbeing",
    response_model=WellbeingOut,
    summary="Ringkasan kesejahteraan",
    description=(
        "Menggabungkan ringkasan tidur TidurKu, data personal Teduh dan Healthify, "
        "serta risiko cuaca. Layanan eksternal yang gagal dilaporkan sebagai "
        "status unavailable tanpa menggagalkan respons."
    ),
)
async def read_wellbeing(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    client: Annotated[TeduhClient, Depends(get_teduh_client)],
    healthify: Annotated[HealthifyClient, Depends(get_healthify_client)],
) -> dict[str, object]:
    return await get_wellbeing(db, current_user, client, healthify)
