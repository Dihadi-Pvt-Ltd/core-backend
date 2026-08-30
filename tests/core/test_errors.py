import io
import json
from collections.abc import Iterator

import httpx
import pytest
from pydantic import BaseModel

from backend.core.config import Settings
from backend.core.errors import ConflictError
from backend.core.logging import _reset_for_tests, configure_logging
from backend.main import create_app


@pytest.fixture(autouse=True)
def _clean_logging() -> Iterator[None]:
    _reset_for_tests()
    yield
    _reset_for_tests()


class _Body(BaseModel):
    n: int


def _client() -> tuple[httpx.AsyncClient, io.StringIO]:
    buf = io.StringIO()
    settings = Settings(app_env="production", log_level="INFO")
    app = create_app(settings)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    @app.get("/conflict")
    async def conflict() -> None:
        raise ConflictError("already exists")

    @app.post("/bad")
    async def bad(body: _Body) -> dict[str, int]:
        return {"n": body.n}

    configure_logging(settings, stream=buf)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://t"), buf


def _lines(buf: io.StringIO, event: str) -> list[dict]:
    return [
        p
        for line in buf.getvalue().splitlines()
        if line.strip()
        if (p := json.loads(line)).get("event") == event
    ]


async def test_unhandled_exception_returns_clean_500() -> None:
    client, buf = _client()
    async with client:
        response = await client.get("/boom")

    assert response.status_code == 500
    body = response.json()
    assert body == {"detail": "Internal Server Error", "request_id": body["request_id"]}
    assert body["request_id"]
    assert "secret internal detail" not in response.text
    assert "RuntimeError" not in response.text

    (logged,) = _lines(buf, "http.unhandled_exception")
    assert logged["level"] == "error"
    assert "exception" in logged  # dict_tracebacks expands exc_info


async def test_app_error_maps_status_and_logs_warning_without_traceback() -> None:
    client, buf = _client()
    async with client:
        response = await client.get("/conflict")

    assert response.status_code == 409
    body = response.json()
    assert body["detail"] == "already exists"
    assert body["code"] == "conflict"
    assert body["request_id"]

    (logged,) = _lines(buf, "app.error")
    assert logged["level"] == "warning"
    assert "exception" not in logged


async def test_validation_error_logs_warning_and_hides_input() -> None:
    client, buf = _client()
    async with client:
        response = await client.post("/bad", json={"n": "not-an-int"})

    assert response.status_code == 422
    assert response.json()["request_id"]

    (logged,) = _lines(buf, "http.validation_error")
    assert logged["level"] == "warning"
    assert logged["error_count"] == 1
    assert "not-an-int" not in buf.getvalue()
