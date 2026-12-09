from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, EmailStr, Field

from ..identity.schemas import IdentitySchema

FEDERATION_AUDIENCES = ("teduh", "healthify")
ALL_FEDERATION_TARGETS = ("teduh", "healthify", "tidurku")


class FederationTokenIn(IdentitySchema):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"audience": "teduh"}]}
    )
    audience: str | None = Field(default=None, max_length=32)


class FederationTokenOut(IdentitySchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"token": "<jwt-eddsa>", "expiresIn": 120}]
        }
    )
    token: str
    expires_in: int


class FederatedIn(IdentitySchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"token": "<jwt-eddsa>"},
                {"token": "<jwt-eddsa>", "password": "kata-sandi-lokal"},
            ]
        }
    )
    token: str = Field(min_length=1)
    password: str | None = None


class FederatedUserOut(IdentitySchema):
    id: str
    email: EmailStr


class FederatedOut(IdentitySchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "accessToken": "<token-lokal-tidurku>",
                    "tokenType": "bearer",
                    "expiresIn": 7200,
                    "user": {
                        "id": "c0a80101-0000-4000-8000-000000000001",
                        "email": "uji@teduh.example",
                    },
                    "created": False,
                    "linked": True,
                }
            ]
        }
    )
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: FederatedUserOut
    created: bool
    linked: bool


class FederationLinkDeleteIn(IdentitySchema):
    provider: str | None = Field(default=None, min_length=1, max_length=32)


class FederationConsentIn(IdentitySchema):
    provider: str = Field(min_length=1, max_length=32)


class EmailVerifyIn(IdentitySchema):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"token": "token-verifikasi-dari-email"}]}
    )
    token: str = Field(min_length=1)


class SetPasswordIn(IdentitySchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "password": "kata-sandi-baru-yang-kuat",
                    "currentPassword": "kata-sandi-lama",
                }
            ]
        }
    )
    password: str
    current_password: str | None = None


class FederationLinkOut(IdentitySchema):
    issuer: str
    subject: str
    linked_at: datetime


class FederationStatusOut(IdentitySchema):
    email_verified: bool
    has_password: bool
    consents: list[str]
    links: list[FederationLinkOut]


class FederationUnlinkOut(IdentitySchema):
    deleted_links: int
    revoked_consents: int


class MessageOut(IdentitySchema):
    message: str
