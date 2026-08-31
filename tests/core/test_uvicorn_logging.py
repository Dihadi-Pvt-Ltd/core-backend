import logging

from backend.core.config import Settings
from backend.core.custom_logging import _reset_for_tests, configure_logging


def test_uvicorn_access_logger_is_disabled() -> None:
    configure_logging(Settings(app_env="production", log_level="INFO"))

    access = logging.getLogger("uvicorn.access")
    assert access.handlers == []
    assert access.propagate is False


def test_uvicorn_error_logger_propagates_to_root() -> None:
    configure_logging(Settings(app_env="production", log_level="INFO"))

    error = logging.getLogger("uvicorn.error")
    assert error.handlers == []
    assert error.propagate is True


def test_sqlalchemy_engine_is_quiet_unless_debug() -> None:
    configure_logging(Settings(app_env="production", log_level="INFO"))
    assert logging.getLogger("sqlalchemy.engine").level == logging.WARNING

    _reset_for_tests()
    configure_logging(Settings(app_env="production", log_level="DEBUG"))
    assert logging.getLogger("sqlalchemy.engine").level == logging.DEBUG
