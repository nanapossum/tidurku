from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, validates

from ..database import Base, UTCDateTime


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    # Akun yang lahir dari federasi tidak punya kata sandi lokal. Kolom dibuat
    # nullable untuk database baru; database lama yang masih NOT NULL memakai
    # placeholder aman (lihat FEDERATED_PASSWORD_PLACEHOLDER).
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    city: Mapped[str | None] = mapped_column(String(60), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    teduh_user_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    healthify_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    share_sleep_data: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="1"
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    @validates("email")
    def normalize_email(self, _key: str, value: str) -> str:
        return value.strip().lower()

    @property
    def has_healthify_linked(self) -> bool:
        return bool(self.healthify_token)
