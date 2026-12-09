from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class EnvironmentSchema(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class EnvironmentFindingOut(EnvironmentSchema):
    factor: Literal["temperature", "caffeine", "screen"]
    correlation: float | None
    direction: Literal["negatif", "positif", "netral"]
    message: str


class WeatherRiskOut(EnvironmentSchema):
    status: Literal["ok", "unavailable", "not_configured"]
    risk_score: int | None
    risk_level: str | None
    humid_days: int | None
    rainy_days: int | None
    horizon_days: int | None


class EnvironmentInsightOut(EnvironmentSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "available": True,
                    "sampleSize": 10,
                    "minRequired": 7,
                    "temperatureAvailable": True,
                    "findings": [
                        {
                            "factor": "temperature",
                            "correlation": 0.35,
                            "direction": "positif",
                            "message": "Kecenderungan positif teramati.",
                        }
                    ],
                    "weatherRisk": {
                        "status": "ok",
                        "riskScore": 77,
                        "riskLevel": "tinggi",
                        "humidDays": 7,
                        "rainyDays": 3,
                        "horizonDays": 7,
                    },
                    "disclaimer": "Hasil ini hanya menggambarkan korelasi.",
                }
            ]
        }
    )
    available: bool
    sample_size: int
    min_required: int = 7
    temperature_available: bool
    findings: list[EnvironmentFindingOut]
    weather_risk: WeatherRiskOut
    disclaimer: str
