import structlog
from asgi_correlation_id import correlation_id
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.core.custom_logging import get_logger

logger = get_logger("backend.errors")


class AppError(Exception):
    """Base for expected, mapped application errors.

    Raise a subclass (or this with an explicit status) from a service when the
    failure is part of normal control flow — not a bug. Handlers log these at
    `warning` with no traceback.
    """

    status_code: int = 400
    code: str = "app_error"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


def _request_id() -> str:
    # structlog's contextvar outlives asgi-correlation-id's on the 500 path,
    # where the handler runs outside CorrelationIdMiddleware.
    bound = structlog.contextvars.get_contextvars().get("request_id")
    return bound or correlation_id.get() or ""


async def _handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    locations = [".".join(str(p) for p in err["loc"]) for err in exc.errors()]
    logger.warning(
        "http.validation_error",
        error_count=len(locations),
        locations=locations,
    )
    return JSONResponse(
        status_code=422,
        content={"detail": "Request validation failed", "request_id": _request_id()},
    )


async def _handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    logger.warning(
        "app.error",
        code=exc.code,
        status=exc.status_code,
        message=exc.message,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.message,
            "code": exc.code,
            "request_id": _request_id(),
        },
    )


async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.error("http.unhandled_exception", exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal Server Error", "request_id": _request_id()},
    )


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)
