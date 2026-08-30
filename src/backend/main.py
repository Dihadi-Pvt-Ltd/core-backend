from fastapi import FastAPI

from backend.core.config import get_settings

settings = get_settings()

app = FastAPI(title="Dihadi Backend")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "env": settings.app_env}
