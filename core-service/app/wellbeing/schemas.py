from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel



class WellbeingSchema(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class TeduhPersonalOut(WellbeingSchema):
    status: Literal["ok", "not_linked", "consent_revoked", "unavailable"]
    data: dict[str, object] | None


class HealthifyPersonalOut(WellbeingSchema):
    status: Literal["ok", "not_linked", "token_expired", "unavailable"]
    medicines: list[dict[str, object]]
    readiness: dict[str, object]


class WeatherRiskOut(WellbeingSchema):
    status: Literal["ok", "missing_location", "unavailable"]
    data: dict[str, object] | None


class SleepImpactOut(WellbeingSchema):
    source: Literal["healthify", "teduh", "weather"]
    severity: Literal["info", "warning", "positive"]
    title: str
    description: str


class WellbeingOut(WellbeingSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "tidurku": {
                        "weekStart": "2026-11-16",
                        "days": [],
                        "averageDurationMinutes": 480,
                        "averageScore": 82,
                        "daysMeetingGoal": 5,
                    },
                    "teduh": {"status": "ok", "data": {"wellbeingScore": 78}},
                    "healthify": {"status": "not_linked", "medicines": [], "readiness": {}},
                    "weatherRisk": {"status": "missing_location", "data": None},
                    "sleepImpacts": [],
                }
            ]
        }
    )
    tidurku: dict[str, object] = Field(
        description="Ringkasan skor, durasi, target, sesi terbaru, dan pola tidur."
    )
    teduh: TeduhPersonalOut = Field(description="Status dan data wellbeing personal Teduh.")
    healthify: HealthifyPersonalOut = Field(
        description="Daftar obat dan data kesiapan personal Healthify."
    )
    weather_risk: WeatherRiskOut
    sleep_impacts: list[SleepImpactOut]
    teduh_aggregate: dict[str, object] | None = None
    sleep: dict[str, object] | None = None
    teduh_personal: dict[str, object] | None = None
