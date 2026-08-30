import time

import structlog
from asgi_correlation_id import correlation_id
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = structlog.get_logger("http.access")


def _client_ip(scope: Scope) -> str | None:
    client = scope.get("client")
    if client:
        return client[0]
    return None


class RequestContextMiddleware:
    """Pure-ASGI middleware: bind the request id, time the request, and emit
    exactly one `http.access` line on completion.

    Pure ASGI (not `BaseHTTPMiddleware`) so streaming responses and
    `BackgroundTasks` stay inside the timing window and the bound context.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        status = 500  # default if the app errors before sending a response

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=correlation_id.get() or "")
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            route = scope.get("route")
            logger.info(
                "http.access",
                **{
                    "http.method": scope["method"],
                    "http.path": getattr(route, "path", scope["path"]),
                    "http.status": status,
                    "http.duration_ms": duration_ms,
                    "client.ip": _client_ip(scope),
                },
            )
