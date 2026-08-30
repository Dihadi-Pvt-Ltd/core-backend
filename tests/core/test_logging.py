import io
import json
import logging
from collections.abc import Iterator

import pytest

from backend.core.config import Settings
from backend.core.logging import _reset_for_tests, configure_logging, get_logger


@pytest.fixture(autouse=True)
def _clean_logging() -> Iterator[None]:
    _reset_for_tests()
    yield
    _reset_for_tests()


def _configure(app_env: str) -> io.StringIO:
    buf = io.StringIO()
    configure_logging(Settings(app_env=app_env, log_level="INFO"), stream=buf)
    return buf


def test_json_line_has_standard_fields() -> None:
    buf = _configure("production")

    get_logger("tests").info("thing.happened", answer=42)

    payload = json.loads(buf.getvalue())
    assert payload["event"] == "thing.happened"
    assert payload["answer"] == 42
    assert payload["level"] == "info"
    assert payload["app_env"] == "production"
    assert "timestamp" in payload


def test_development_uses_console_renderer_not_json() -> None:
    buf = _configure("development")

    get_logger("tests").info("thing.happened")

    line = buf.getvalue()
    assert "thing.happened" in line
    with pytest.raises(json.JSONDecodeError):
        json.loads(line)


def _render_kind(line: str) -> str:
    try:
        json.loads(line)
        return "json"
    except json.JSONDecodeError:
        return "keyvalue" if "event='" in line else "console"


@pytest.mark.parametrize(
    ("app_env", "log_format", "log_level", "kind", "level"),
    [
        ("development", "auto", None, "console", logging.DEBUG),
        ("production", "auto", None, "json", logging.INFO),
        ("test", "auto", None, "keyvalue", logging.WARNING),
        ("production", "console", None, "console", logging.INFO),
        ("development", "json", None, "json", logging.DEBUG),
        ("production", "auto", "DEBUG", "json", logging.DEBUG),
    ],
)
def test_renderer_and_level_matrix(
    app_env: str, log_format: str, log_level: str | None, kind: str, level: int
) -> None:
    kwargs: dict[str, object] = {"_env_file": None, "app_env": app_env, "log_format": log_format}
    if log_level is not None:
        kwargs["log_level"] = log_level
    buf = io.StringIO()
    configure_logging(Settings(**kwargs), stream=buf)

    get_logger("tests").warning("thing")

    assert _render_kind(buf.getvalue().strip()) == kind
    assert logging.getLogger().level == level


def test_configure_is_idempotent() -> None:
    buf = _configure("production")
    configure_logging(Settings(app_env="production", log_level="INFO"), stream=buf)

    get_logger("tests").info("once")

    assert len(buf.getvalue().strip().splitlines()) == 1
    assert len(logging.getLogger().handlers) == 1
