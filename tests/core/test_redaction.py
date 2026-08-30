import io
import json
import random
from collections.abc import Iterator

import pytest

from backend.core.config import Settings
from backend.core.logging import (
    _reset_for_tests,
    bind_phone,
    configure_logging,
    get_logger,
)


@pytest.fixture(autouse=True)
def _clean_logging() -> Iterator[None]:
    _reset_for_tests()
    yield
    _reset_for_tests()


def _render(**kwargs: object) -> str:
    buf = io.StringIO()
    configure_logging(Settings(app_env="production", log_level="INFO"), stream=buf)
    get_logger("tests").info("evt", **kwargs)
    return buf.getvalue()


@pytest.mark.parametrize(
    ("kwargs", "forbidden"),
    [
        ({"code": "123456"}, ["123456"]),
        ({"authorization": "Bearer abc.def.ghi"}, ["abc.def.ghi", "Bearer"]),
        ({"refresh_token": "rt_secret_value"}, ["rt_secret_value"]),
        ({"password": "hunter2"}, ["hunter2"]),
        ({"phone": "+919876543210"}, ["9876543210", "919876543210"]),
        ({"user": {"phone": "+919876543210"}}, ["9876543210"]),
        ({"items": [{"otp": "999888"}]}, ["999888"]),
        ({"msg": "call +91 98765 43210 now"}, ["98765 43210", "9876543210"]),
    ],
)
def test_forbidden_values_never_reach_output(
    kwargs: dict[str, object], forbidden: list[str]
) -> None:
    out = _render(**kwargs)
    for needle in forbidden:
        assert needle not in out


def test_phone_masking_keeps_a_suffix() -> None:
    out = _render(phone="+919876543210")
    assert "•••••3210" in out


def test_random_codes_never_survive() -> None:
    rng = random.Random(0)
    for _ in range(100):
        code = f"{rng.randint(0, 999999):06d}"
        out = _render(code=code)
        assert code not in out


@pytest.mark.parametrize(
    "value",
    ["2026-08-30T20:36:02.890602Z", "f47ac10b-58cc-4372-a567-0e02b2c3d479", 12.34, 5432],
)
def test_benign_values_pass_through(value: object) -> None:
    payload = json.loads(_render(field=value))
    assert payload["field"] == value


def test_bind_phone_binds_only_suffix() -> None:
    buf = io.StringIO()
    configure_logging(Settings(app_env="production", log_level="INFO"), stream=buf)
    log = bind_phone(get_logger("tests"), "+919876543210")
    log.info("otp.sent")

    payload = json.loads(buf.getvalue())
    assert payload["phone_suffix"] == "3210"
    assert "9876543210" not in buf.getvalue()
