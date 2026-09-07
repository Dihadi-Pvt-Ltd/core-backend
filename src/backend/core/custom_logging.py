import logging
import re
import sys
from typing import TextIO

import structlog
from structlog.types import EventDict, Processor

from backend.core.config import Settings, get_settings

# DenyList for sensitive keys to redact automatically (case-insensitive).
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

# Keys whose values are internal machinery, not user data — leave them alone.
_SKIP_SCRUB_KEYS = {"exc_info", "stack", "stack_info"}

# E.164-ish run: optional +, then a digit-led group with space/hyphen
# separators. The alphanumeric boundaries stop it matching digit runs embedded
# in a longer token (hex request ids, UUIDs, ISO timestamps); the digit-count
# check in `_mask_phones` rejects anything outside 10-15 digits.
_PHONE_RE = re.compile(r"(?<![A-Za-z0-9])\+?\d[\d\s\-]{8,13}\d(?![A-Za-z0-9])")


def _mask_phones(text: str) -> str:
    def _sub(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group())
        if not 10 <= len(digits) <= 15:
            return match.group()
        return "•••••" + digits[-4:]

    return _PHONE_RE.sub(_sub, text)


def _scrub(value: object) -> object:
    """Recursively mask phone-like substrings and denylisted nested keys."""
    if isinstance(value, dict):
        return {k: (_REDACTED if k.lower() in REDACT_KEYS else _scrub(v)) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return type(value)(_scrub(v) for v in value)
    if isinstance(value, str):
        return _mask_phones(value)
    return value


# Set once `configure_logging` has run in this process. Guards against stacking
# handlers on repeated calls (`uvicorn --reload`, the test suite, `create_app()`
# invoked per test). `_reset_for_tests` clears it so a fixture can reconfigure.
_CONFIGURED = False


def redact_sensitive_data(_: object, __: str, event_dict: EventDict) -> EventDict:
    """Mask denylisted keys and phone-like substrings, recursing into nested
    dicts and lists. Runs last in the chain so it sees every added field."""
    if get_settings().app_env=="development":
        return event_dict
    for key in list(event_dict):
        if key.lower() in REDACT_KEYS:
            event_dict[key] = _REDACTED
        elif key not in _SKIP_SCRUB_KEYS:
            event_dict[key] = _scrub(event_dict[key])
    return event_dict


def bind_phone(logger: structlog.stdlib.BoundLogger, phone: str) -> structlog.stdlib.BoundLogger:
    """Blessed way to reference a phone in logs: bind only the last-4 suffix.

    No code path should ever bind or log a full phone number directly.
    """
    digits = re.sub(r"\D", "", phone)
    return logger.bind(phone_suffix=digits[-4:])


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

    # 2. Resolve the renderer. `auto` picks per environment: console in
    #    development, quiet key-value to stderr in test, JSON everywhere else.
    #    An explicit `json` / `console` always wins. ConsoleRenderer
    #    pretty-prints exc_info itself; JSONRenderer needs it expanded first.
    fmt: str = settings.log_format
    if fmt == "auto":
        fmt = {"development": "console", "test": "keyvalue"}.get(app_env, "json")

    if fmt == "console":
        render_chain: list[Processor] = [structlog.dev.ConsoleRenderer(colors=True)]
        out_stream: TextIO = stream or sys.stdout
    elif fmt == "keyvalue":
        render_chain = [
            structlog.processors.KeyValueRenderer(key_order=["timestamp", "level", "event"])
        ]
        out_stream = stream or sys.stderr
    else:
        render_chain = [
            structlog.processors.dict_tracebacks,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ]
        out_stream = stream or sys.stdout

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

    handler = logging.StreamHandler(out_stream)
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
