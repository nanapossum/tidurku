from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel



class WellbeingSchema(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class WellbeingOut(WellbeingSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "sleep": {
                        "weekStart": "2026-11-16",
                        "days": [],
                        "averageDurationMinutes": 480,
                        "averageScore": 82,
                        "daysMeetingGoal": 5,
                    },
                    "teduhPersonal": {"status": "ok", "wellbeingScore": 78},
                    "teduhAggregate": {"status": "ok", "index": 0.72},
                }
            ]
        }
    )
    sleep: dict[str, object] = Field(
        description="Ringkasan skor, durasi, target, sesi terbaru, dan pola tidur."
    )
    teduh_personal: dict[str, object] = Field(
        description="Ringkasan kesejahteraan personal dari Teduh."
    )
    teduh_aggregate: dict[str, object] = Field(
        description="Indeks kesejahteraan agregat dari Teduh."
    )
    healthify: dict[str, object] = Field(
        description="Daftar obat dan data kesiapan personal Healthify."
    )
    weather_risk: dict[str, object]
    sleep_impacts: list[dict[str, str]]
