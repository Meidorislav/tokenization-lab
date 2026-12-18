"""Local FastAPI application for Tokenization Lab."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException

from .api import data, history, interactive
from .datasets import Model
from .db import Run


class Error(Model):
    code: str = Field(
        description="Stable identifier for localization",
        examples=[
            "invalid_request",
            "dataset_version_unavailable",
            "dataset_files_unavailable",
            "document_without_tokens",
            "run_not_completed",
        ],
    )
    fields: list[str]


def error(status: int, code: str, fields: list[str] | None = None) -> JSONResponse:
    return JSONResponse(
        Error(code=code, fields=fields or []).model_dump(), status_code=status
    )


app = FastAPI(
    title="Tokenization Lab",
    version="1.0.0",
    description="All token offsets are zero-based Unicode code points in the original text, with half-open intervals [start, end). Sandbox bodies are never persisted.",
)


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
    code = {
        400: "invalid_request",
        405: "method_not_allowed",
    }.get(exc.status_code, "not_found" if exc.detail == "Not Found" else exc.detail)
    return error(exc.status_code, code)


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Never echo the rejected input or validation context.
    return error(
        422,
        "invalid_request",
        [".".join(map(str, e["loc"])) for e in exc.errors()[:10]],
    )


@app.exception_handler(SQLAlchemyError)
async def database_error(_: Request, exc: SQLAlchemyError) -> JSONResponse:
    if isinstance(exc, (OperationalError, PoolTimeout)) or (
        isinstance(exc, DBAPIError) and exc.connection_invalidated
    ):
        return error(503, "database_unavailable")
    logging.getLogger(__name__).exception("Database operation failed")
    return error(500, "internal_error")


@app.get("/readyz", responses={503: {"model": Error}})
def ready(db: data.DB) -> dict[str, bool]:
    """Check PostgreSQL connectivity and the migrated queue table."""
    try:
        db.execute(select(Run.id).limit(0))
    except SQLAlchemyError as exc:
        raise HTTPException(503, "database_unavailable") from exc
    return {"ready": True}


responses: dict[int | str, dict[str, Any]] = {
    status: {"model": Error, "description": message}
    for status, message in {
        400: "Malformed request body",
        404: "Unknown resource or dataset version",
        409: "Unavailable files or incomplete run",
        422: "Invalid input, size, tokenization settings or document",
        500: "Internal error",
        503: "Database unavailable",
    }.items()
}
for router in (data.router, interactive.router, history.router):
    app.include_router(router, prefix="/api/v1", responses=responses)
