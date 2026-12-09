from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base, UTCDateTime


def _uuid() -> str:
    return str(uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class EmailVerification(Base):
    __tablename__ = "email_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=_now,
    )


class FederationLink(Base):
    __tablename__ = "federation_links"
    __table_args__ = (
        UniqueConstraint("issuer", "subject", name="uq_federation_link_issuer_subject"),
        UniqueConstraint("user_id", "issuer", name="uq_federation_link_user_issuer"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    issuer: Mapped[str] = mapped_column(String(32), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    linked_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=_now,
    )


class OutboundFederationConsent(Base):
    __tablename__ = "outbound_federation_consents"
    __table_args__ = (
        UniqueConstraint("user_id", "target", name="uq_outbound_consent_user_target"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target: Mapped[str] = mapped_column(String(32), nullable=False)
    consented_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=_now,
    )


class FederationJti(Base):
    __tablename__ = "federation_jti"
    __table_args__ = (UniqueConstraint("jti", name="uq_federation_jti_value"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    issuer: Mapped[str] = mapped_column(String(32), nullable=False)
    jti: Mapped[str] = mapped_column(String(255), nullable=False)
    used_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=_now,
    )
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
