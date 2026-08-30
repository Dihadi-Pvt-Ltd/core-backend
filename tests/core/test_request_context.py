import asyncio
import io
import json
from collections.abc import Iterator

import httpx
import pytest

from backend.core.config import Settings
from backend.core.logging import _reset_for_tests, configure_logging, get_logger
from backend.main import create_app


@pytest.fixture(autouse=True)
def _clean_logging() -> Iterator[None]:
    _reset_for_tests()
    yield
    _reset_for_tests()


def _events(buf: io.StringIO, name: str) -> list[dict]:
    return [
        payload
        for line in buf.getvalue().splitlines()
        if line.strip()
        if (payload := json.loads(line)).get("event") == name
    ]


def _build() -> tuple[httpx.ASGITransport, io.StringIO]:
    buf = io.StringIO()
    settings = Settings(app_env="production", log_level="INFO")
    app = create_app(settings)

    @app.get("/slow")
    async def slow() -> dict[str, str]:
        await asyncio.sleep(0.05)
        get_logger("tests.route").info("handler.slow")
        return {"which": "slow"}

    @app.get("/fast")
    async def fast() -> dict[str, str]:
        get_logger("tests.route").info("handler.fast")
        return {"which": "fast"}

    @app.get("/items/{item_id}")
    async def item(item_id: str) -> dict[str, str]:
        return {"item_id": item_id}

    # Re-point the handler at our buffer (create_app configured stdout).
    configure_logging(settings, stream=buf)
    return httpx.ASGITransport(app=app), buf


async def test_access_line_and_handler_share_request_id() -> None:
    transport, buf = _build()
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        response = await client.get("/fast")

    assert response.headers["x-request-id"]
    access = _events(buf, "http.access")[0]
    handler = _events(buf, "handler.fast")[0]
    assert access["request_id"]
    assert access["request_id"] == handler["request_id"]
    assert access["request_id"] == response.headers["x-request-id"]


async def test_exactly_one_access_line_per_request() -> None:
    transport, buf = _build()
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        await client.get("/fast")

    assert len(_events(buf, "http.access")) == 1


async def test_concurrent_requests_do_not_share_context() -> None:
    transport, buf = _build()
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        await asyncio.gather(client.get("/slow"), client.get("/fast"))

    slow_id = _events(buf, "handler.slow")[0]["request_id"]
    fast_id = _events(buf, "handler.fast")[0]["request_id"]
    assert slow_id and fast_id
    assert slow_id != fast_id


async def test_access_path_is_route_template_not_concrete_path() -> None:
    transport, buf = _build()
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        await client.get("/items/abc-123")

    access = _events(buf, "http.access")[0]
    assert access["http.path"] == "/items/{item_id}"
    assert access["http.status"] == 200
