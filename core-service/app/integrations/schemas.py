from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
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
    teduh_user_id: str = Field(min_length=1, max_length=120)

    @field_validator("teduh_user_id")
    @classmethod
    def reject_blank_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("teduhUserId tidak boleh kosong.")
        return value


class TeduhLinkOut(IntegrationSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"teduhUserId": "teduh-user-123", "linked": True}]
        }
    )
    teduh_user_id: str | None
    linked: bool


class HealthifyLinkIn(IntegrationSchema):
    access_token: str | None = Field(default=None, min_length=1, max_length=8192)
    healthify_token: str | None = Field(default=None, min_length=1, max_length=8192)
    token: str | None = Field(default=None, min_length=1, max_length=8192)

    @model_validator(mode="after")
    def require_token(self) -> "HealthifyLinkIn":
        if not (self.access_token or self.healthify_token or self.token):
            raise ValueError("Token Healthify wajib diisi.")
        return self

    @field_validator("access_token", "healthify_token", "token")
    @classmethod
    def strip_token(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    def selected_token(self) -> str:
        return self.access_token or self.healthify_token or self.token or ""


class HealthifyLinkOut(IntegrationSchema):
    linked: bool
