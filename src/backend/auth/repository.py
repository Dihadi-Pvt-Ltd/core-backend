
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from backend.auth.models import OtpChallenge
from backend.core.config import Settings
from backend.core.time import now


class OtpChallengeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
            self,
            *,
            phone: str,
            code_hash: str,
            purpose: str,
            expires_at: datetime,
            max_attempts: int = 3,
            request_ip: str | None = None,
            debug_code: str | None = None
        ) -> OtpChallenge:
        """Create and stage a new OtpChallenge record in the active transaction."""

        challenge = OtpChallenge(
            phone=phone,
            code_hash=code_hash,
            purpose=purpose,
            expires_at=expires_at,
            max_attempts=max_attempts,
            request_ip=request_ip,
            debug_code=debug_code
        )

        self.session.add(challenge)
        await self.session.flush()

        return challenge

    async def latest_live_for_phone(self, *, phone: str, purpose: str = "login") -> OtpChallenge | None:
        """
        Find the latest valid, unconsumed, unexpired, and unlocked OTP challenge for a phone.
        """
        current_time = now()
        stmt = (
            select(OtpChallenge)
            .where(
                OtpChallenge.phone == phone,
                OtpChallenge.purpose == purpose,
                OtpChallenge.consumed_at.is_(None),
                OtpChallenge.expires_at > current_time,
                OtpChallenge.attempts < OtpChallenge.max_attempts,
            )
            .order_by(OtpChallenge.created_at.desc())
            .limit(1)
        )

        result = await self.session.scalars(stmt)
        return result.first()


    async def count_for_phone_since(self, phone: str, ts: datetime)  -> int:
        """Gives out the number of OTP generation attempts after a certain datetime"""
        # TODO: complete as required; Mostly used for rate-limiting; will implement this after core flow is developed
        pass

    async def count_for_ip_since(self, ip: str, ts: datetime) -> int:
        """Gives out the number of OTP generation attempts after a certain datetime from that specific IP add"""
        # TODO: complete as required; Mostly used for rate-limiting; will implement this after core flow is developed

    async def increment_attempts(
            self,
            challenge: OtpChallenge,
    ) -> int | None:
        """Atomically increment the attempt counter for the OTP"""
        stmt = (
            update(OtpChallenge)
            .where(
                OtpChallenge.id == challenge.id,
                OtpChallenge.consumed_at.is_(None),
                OtpChallenge.attempts < OtpChallenge.max_attempts,
            )
            .values(
                attempts = OtpChallenge.attempts + 1,
            )
            .returning(OtpChallenge.attempts)
        )

        result = await self.session.execute(stmt)
        new_attempts = result.scalar_one_or_none()

        if new_attempts is not None:
            # Keep the already-loaded object consistent.
            challenge.attempts = new_attempts

        return new_attempts

    async def mark_consumer(self, challenge: OtpChallenge, *, consumed_at: datetime) -> bool:
        """
        Atomically mark a challenge as consumed only if it hasn't been consumed yet.
        Returns true of successfully updated, False if already consumed or not found (prevents race conditions),
        """

        timestamp = consumed_at or now()
        stmt = (
            update(OtpChallenge)
            .where(
                OtpChallenge.id == challenge.id,
                OtpChallenge.consumed_at.is_(None),
            )
            .values(consumed_at=timestamp)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
    
        