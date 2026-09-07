from fastapi import Depends
from backend.core.config import Settings, get_settings
from backend.auth.sender import get_otp_sender, OtpSender

async def get_otp_sender_dep(settings: Settings = Depends(get_settings)) -> OtpSender:
    """Dependency: provide OtpSender to routes and services."""
    return get_otp_sender(settings)

