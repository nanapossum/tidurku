from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from ..analysis.schemas import WeeklySummaryOut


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
    sleep: WeeklySummaryOut
    teduh_personal: dict[str, object] = Field(
        description="Ringkasan kesejahteraan personal dari Teduh."
    )
    teduh_aggregate: dict[str, object] = Field(
        description="Indeks kesejahteraan agregat dari Teduh."
    )
