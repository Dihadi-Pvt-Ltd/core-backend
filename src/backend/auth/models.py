from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.base import Base
from backend.db.mixins import TimeStampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    # Import-only for type checkers. At runtime SQLAlchemy resolves "User" via its
    # mapped-class registry;
    from backend.accounts.models import User

# TODO: add max length to columns
class OtpChallenge(UUIDPrimaryKeyMixin, TimeStampMixin, Base):
    __tablename__ = "otp_challenges"

    # Phone number (indexed for cooldown lookups)
    phone: Mapped[str] = mapped_column(String, nullable=False)

    # Code hash (HMAC-SHA256 hex digest)
    code_hash: Mapped[str] = mapped_column(String, nullable=False)

    # Purpose (e.g. "login", "change_phone")
    purpose: Mapped[str] = mapped_column(String, default="login")

    # Attempt tracking
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=5)

    # Expiry
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Consumption (set on first successful verify)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True),
                                                         nullable=True)

    # Abuse analysis
    request_ip: Mapped[str | None] = mapped_column(String, nullable=True)

    # Debug Only (populated when APP_ENV == "test")
    debug_code: Mapped[str | None] = mapped_column(String, nullable=True)

    # indexes
    __table_args__ = (
        Index("idx_otp_challenges_phone_created", "phone", "created_at"),
        Index("idx_otp_challenges_unconsumed", "phone", postgresql_where=consumed_at.is_(None)),
    )


class AuthSession(UUIDPrimaryKeyMixin, TimeStampMixin, Base):
    __tablename__ = "auth_sessions"

    # FK to user (cascade delete)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                          nullable=False,
                                          index=True)

    # Current refresh token hash
    refresh_hash: Mapped[str] = mapped_column(String, nullable=False, index=True)

    # Previous refresh token (for rotation + reuse detection)
    previous_hash: Mapped[str | None] = mapped_column(String, nullable=True)

    # Session Expiry
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Revocation timestamp (logout or reuse detected)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True),
                                                        nullable=True)

    # User agent (optional, for session fingerprinting)
    user_agent: Mapped[str | None] = mapped_column(String, nullable=True)

    # IPs
    created_ip: Mapped[str | None] = mapped_column(String, nullable=True)
    last_used_ip: Mapped[str | None] = mapped_column(String, nullable=True)

    # Last activity
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True),
                                                          nullable=True)

    # Relationship to user (eager-loaded)
    user: Mapped[User] = relationship(lazy="selectin")
