from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel


class IntegrationSchema(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
        extra="forbid",
    )


class TeduhLinkIn(IntegrationSchema):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"teduh_user_id": "teduh-user-123"}]}
    )
    teduh_user_id: str = Field(max_length=120)

    @field_validator("teduh_user_id")
    @classmethod
    def strip_id(cls, value: str) -> str:
        value = value.strip()
        return value


class TeduhLinkOut(IntegrationSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{
                "connected": True,
                "provider": "teduh",
                "teduhUserId": "teduh-user-123",
                "message": "Akun Teduh berhasil ditautkan.",
            }]
        }
    )
    connected: bool
    provider: Literal["teduh"] = "teduh"
    teduh_user_id: str | None = None
    message: str


class HealthifyLinkIn(IntegrationSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"access_token": "header.payload.signature"}]
        }
    )
    access_token: str | None = Field(default=None, max_length=8192)
    healthify_token: str | None = Field(default=None, max_length=8192)
    token: str | None = Field(default=None, max_length=8192)

    @field_validator("access_token", "healthify_token", "token")
    @classmethod
    def strip_token(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    def selected_token(self) -> str:
        value = self.access_token or self.healthify_token or self.token or ""
        value = value.strip()
        if value[:7].casefold() == "bearer ":
            value = value[7:].strip()
        return value


class HealthifyLinkOut(IntegrationSchema):
    connected: bool
    provider: Literal["healthify"] = "healthify"
    has_healthify_linked: bool
    message: str
