import io
import json
from collections.abc import Callable, Iterator

import pytest

from backend.core.config import Settings
from backend.core.custom_logging import _reset_for_tests, configure_logging


@pytest.fixture(autouse=True)
def _reset_logging() -> Iterator[None]:
    """Give every test a clean logging config and tear it down afterwards."""
    _reset_for_tests()
    yield
    _reset_for_tests()


@pytest.fixture
def render_logs() -> Callable[..., io.StringIO]:
    """Configure logging to a captured stream. Call with Settings overrides,
    e.g. `render_logs(app_env="production")`, and read the buffer after logging.
    """

    def _factory(**overrides: object) -> io.StringIO:
        kwargs: dict[str, object] = dict(overrides)
        kwargs.setdefault("_env_file", None)
        kwargs.setdefault("app_env", "production")
        kwargs.setdefault("log_level", "INFO")
        buf = io.StringIO()
        configure_logging(Settings(**kwargs), stream=buf)  # type: ignore[arg-type]
        return buf

    return _factory


@pytest.fixture
def log_events() -> Callable[[io.StringIO, str | None], list[dict]]:
    """Parse JSON log lines out of a captured stream, optionally by event name."""

    def _parse(buf: io.StringIO, event: str | None = None) -> list[dict]:
        out = []
        for line in buf.getvalue().splitlines():
            if not line.strip():
                continue
            payload = json.loads(line)
            if event is None or payload.get("event") == event:
                out.append(payload)
        return out

    return _parse
