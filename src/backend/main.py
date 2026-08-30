from importlib.metadata import PackageNotFoundError, version

from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import FastAPI

from backend.core.config import Settings, get_settings
from backend.core.logging import configure_logging, get_logger
from backend.core.middleware import RequestContextMiddleware

try:
    __version__ = version("dihadi-backend")
except PackageNotFoundError:  # pragma: no cover - only hit outside an install
    __version__ = "0.0.0"


def _install_middleware(app: FastAPI) -> None:
    # Starlette applies middleware outermost-first in reverse registration
    # order. Register RequestContextMiddleware first and CorrelationIdMiddleware
    # last so the correlation ID exists before RequestContextMiddleware reads it.
    # `validator=lambda _: False` rejects any inbound X-Request-ID (no trusted
    # proxy in front today) and forces a fresh UUID4 per request.
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(CorrelationIdMiddleware, validator=lambda _: False)


def _install_error_handlers(app: FastAPI) -> None:
    # TODO(phase5): RequestValidationError -> 422, AppError -> mapped status,
    # catch-all Exception -> 500 with traceback logged and a clean body.
    pass


def _include_routers(app: FastAPI) -> None:
    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "env": app.state.settings.app_env}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)

    app = FastAPI(title="Dihadi Backend", version=__version__, debug=False)
    app.state.settings = settings

    _install_middleware(app)
    _install_error_handlers(app)
    _include_routers(app)

    get_logger(__name__).info(
        "app.startup",
        app_env=settings.app_env,
        service=settings.service_name,
        version=__version__,
    )
    return app


app = create_app()
