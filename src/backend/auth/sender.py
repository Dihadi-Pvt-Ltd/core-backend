from typing import Protocol

from backend.core.config import Settings, get_settings
from backend.core.custom_logging import get_logger

logger = get_logger(__name__)

class OtpSender(Protocol):
    async def send_otp(self, phone: str, raw_code: str, *, purpose: str) -> None:
        ...



class StubOTPSender:
    """Stud OTP sender for development / testing purpose"""

    def __init__(self, settings: Settings) -> None:
        self.settings = get_settings()

    async def send_otp(self, phone: str, raw_code: str, *, purpose: str) -> None:
        if self.settings.app_env == "development":
            # Dev: log code visibility for manual testing
            logger.info(
                f"Send OTP [{self.settings.app_env}]",
                phone=phone, 
                otp=raw_code,
                purpose=purpose
            )

        else:
            logger.warning(f"Send OTP: {self.settings.app_env}", phone=phone, 
                           purpose=purpose, 
                           message=f"OTP Sender not configured for {self.settings.app_env}")

def get_otp_sender(settings: Settings) -> OtpSender:
    """Factory: return the appropiate OTP sender based on settings."""
    if settings.otp_sender == "stub":
        return StubOTPSender(settings)
    else: 
        raise ValueError("Sender not yet implemented")

