import logging
import sys
from typing import TextIO

import structlog
from structlog.types import EventDict, Processor

from backend.core.config import Settings

# DenyList for sensitive keys to redact automatically.
REDACT_KEYS = {
    "password",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "secret",
    "otp",
    "otp_code",
    "code",
    "pepper",
}

_REDACTED = "***REDACTED***"

# Set once `configure_logging` has run in this process. Guards against stacking
# handlers on repeated calls (`uvicorn --reload`, the test suite, `create_app()`
# invoked per test). `_reset_for_tests` clears it so a fixture can reconfigure.
_CONFIGURED = False


def redact_sensitive_data(_: object, __: str, event_dict: EventDict) -> EventDict:
    """Processor to redact sensitive keys from log event dicts."""
    for key in list(event_dict):
        if key.lower() in REDACT_KEYS:
            event_dict[key] = _REDACTED
    return event_dict


def _add_app_env(app_env: str) -> Processor:
    """Build a processor that stamps `app_env` on every line."""

    def processor(_: object, __: str, event_dict: EventDict) -> EventDict:
        event_dict.setdefault("app_env", app_env)
        return event_dict

    return processor


def configure_logging(settings: Settings, *, stream: TextIO | None = None) -> None:
    """Configure structlog routed through stdlib logging.

    Idempotent: repeated calls replace the root handler rather than stacking it,
    and the `_CONFIGURED` guard short-circuits the common no-op case. Pass
    `stream` to render somewhere other than stdout (tests capture with a
    `StringIO`).
    """
    global _CONFIGURED
    if _CONFIGURED and stream is None:
        return

    app_env = settings.app_env
    log_level = settings.log_level

    # 1. Processors shared by structlog-native and stdlib ("foreign") records.
    #    Redaction runs last so it sees every field any earlier processor added.
    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        _add_app_env(app_env),
        redact_sensitive_data,
    ]

    # 2. Select renderer based on environment. ConsoleRenderer pretty-prints
    #    exc_info itself; JSONRenderer needs the traceback expanded first.
    #    TODO(phase6): key-value renderer to stderr for `app_env == "test"`,
    #    and `log_format="auto"|"json"|"console"` resolution.
    if app_env == "development":
        render_chain: list[Processor] = [structlog.dev.ConsoleRenderer(colors=True)]
    else:
        render_chain = [
            structlog.processors.dict_tracebacks,
            structlog.processors.JSONRenderer(),
        ]

    # 3. Configure structlog. Records are handed off to stdlib logging so that
    #    Uvicorn's own loggers share this formatting.
    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # 4. Configure the stdlib handler / formatter.
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            *render_chain,
        ],
    )

    handler = logging.StreamHandler(stream or sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(log_level.upper())

    # Uvicorn installs its own dictConfig before importing the app: per-logger
    # handlers with propagate=False. Undo that so its lines flow through our
    # single root handler and come out in the same shape.
    for name in ("uvicorn", "uvicorn.error"):
        lg = logging.getLogger(name)
        lg.handlers = []
        lg.propagate = True

    # RequestContextMiddleware owns the access line; drop Uvicorn's entirely.
    access_logger = logging.getLogger("uvicorn.access")
    access_logger.handlers = []
    access_logger.propagate = False

    # Keep chatty third parties out of INFO unless we're deliberately at DEBUG.
    noisy_level = "DEBUG" if log_level.upper() == "DEBUG" else "WARNING"
    for name in ("sqlalchemy.engine", "alembic"):
        logging.getLogger(name).setLevel(noisy_level)

    _CONFIGURED = True


def _reset_for_tests() -> None:
    """Undo `configure_logging` so a test fixture can reconfigure cleanly."""
    global _CONFIGURED
    structlog.reset_defaults()
    logging.getLogger().handlers = []
    _CONFIGURED = False


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
