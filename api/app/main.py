"""FastAPI application factory.

The API is a modular monolith. Routers are registered by module in dependency
order; every protected router resolves the caller on the server (ADR-001).
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import db
from app.config import get_settings
from app.errors import AppError, ERROR_STATUS
from app.migrations.runner import apply_migrations
from app.request_id import REQUEST_ID_HEADER, bind_request_id, current_request_id, new_request_id

log = logging.getLogger("medlattice")


class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:  # pragma: no cover - trivial
        record.request_id = current_request_id() or "-"
        return True


def configure_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s")
    )
    handler.addFilter(_RequestIdFilter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    logging.getLogger("medlattice").setLevel(level)


def _envelope(code: str, message: str, details=None, extra=None) -> dict:
    error: dict = {"code": code, "message": message, "request_id": current_request_id() or ""}
    if details:
        error["details"] = details
    if extra:
        error.update(extra)
    return {"error": error}


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    db.open_pool(settings.database_url)
    with db.connection() as conn:
        apply_migrations(conn)
    log.info("MedLattice API started")
    try:
        yield
    finally:
        db.close_pool()


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(
        title="MedLattice™ API",
        version="0.1.0",
        description=(
            "Healthcare data quality, analytics and bounded FHIR R4 interoperability "
            "over synthetic records. Not a FHIR server; see docs/decisions/ADR-010."
        ),
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER, "If-Match"],
        expose_headers=[REQUEST_ID_HEADER],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request_id = new_request_id(request.headers.get(REQUEST_ID_HEADER))
        bind_request_id(request_id)
        response = await call_next(request)
        # Cleared only on the success path: on an unhandled exception the outermost error
        # handler still needs the ID for the sanitized envelope.
        bind_request_id("")
        response.headers[REQUEST_ID_HEADER] = request_id
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        if exc.status >= 500:
            log.error("application error %s", exc.code)
        return JSONResponse(
            status_code=exc.status,
            content=_envelope(exc.code, exc.message, exc.details, exc.extra),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        details = []
        for err in exc.errors():
            location = ".".join(str(part) for part in err.get("loc", ()) if part != "body")
            details.append({"field": location or "body", "rule": err.get("type", "invalid")})
        return JSONResponse(
            status_code=400,
            content=_envelope("VALIDATION_ERROR", "Request parameters are invalid", details),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        code = {404: "NOT_FOUND", 405: "INVALID_REQUEST", 413: "PAYLOAD_TOO_LARGE"}.get(
            exc.status_code, "INVALID_REQUEST" if exc.status_code < 500 else "INTERNAL_ERROR"
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(code, str(exc.detail) if exc.status_code < 500 else "Request failed"),
            headers=getattr(exc, "headers", None) or {},
        )

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception):
        log.exception("unhandled error")
        return JSONResponse(
            status_code=500,
            content=_envelope("INTERNAL_ERROR", "An internal error occurred"),
        )

    from app.health.routes import router as health_router

    app.include_router(health_router, prefix="/api/v1")

    for module in ("auth", "imports", "review", "fhir", "analytics", "audit"):
        try:
            routes = __import__(f"app.{module}.routes", fromlist=["router"])
        except ModuleNotFoundError as exc:  # module not implemented yet
            if exc.name not in (f"app.{module}", f"app.{module}.routes"):
                raise
            continue
        app.include_router(routes.router, prefix="/api/v1")
        if module == "imports":
            app.include_router(routes.finding_router, prefix="/api/v1")

    return app


app = create_app()
