from datetime import datetime, timezone

def now() -> datetime:
    """Returns timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)