"""Structured API errors: every error response is {"error": {"code", "message", "details"}}."""
from __future__ import annotations

import json
import logging
from enum import Enum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import API_PREFIX

logger = logging.getLogger("backend")


class ErrorCode(str, Enum):
    INVALID_FILTER = "invalid_filter"
    CITY_NOT_FOUND = "city_not_found"
    LOCATION_NOT_FOUND = "location_not_found"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    LIMIT_TOO_LARGE = "limit_too_large"
    INVALID_PREDICTION_INPUT = "invalid_prediction_input"
    ARTIFACT_UNAVAILABLE = "artifact_unavailable"
    MODEL_NOT_LOADED = "model_not_loaded"
    INTERNAL_ERROR = "internal_error"


HTTP_STATUS = {
    ErrorCode.INVALID_FILTER: 400,
    ErrorCode.CITY_NOT_FOUND: 404,
    ErrorCode.LOCATION_NOT_FOUND: 404,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.METHOD_NOT_ALLOWED: 405,
    ErrorCode.LIMIT_TOO_LARGE: 413,
    ErrorCode.INVALID_PREDICTION_INPUT: 422,
    ErrorCode.ARTIFACT_UNAVAILABLE: 503,
    ErrorCode.MODEL_NOT_LOADED: 503,
    ErrorCode.INTERNAL_ERROR: 500,
}

DESCRIPTIONS = {
    ErrorCode.INVALID_FILTER: "Query parameters are malformed or out of range",
    ErrorCode.CITY_NOT_FOUND: "The city is not in the loaded data",
    ErrorCode.LOCATION_NOT_FOUND: "The location is not in the loaded data",
    ErrorCode.NOT_FOUND: "Unknown route or layer type",
    ErrorCode.METHOD_NOT_ALLOWED: "HTTP method not allowed on this route",
    ErrorCode.LIMIT_TOO_LARGE: "limit is above the hard cap (5000 records; 30000 for /layers/network-aadt)",
    ErrorCode.INVALID_PREDICTION_INPUT: "Prediction body does not match the model input schema",
    ErrorCode.ARTIFACT_UNAVAILABLE: "A required output of another team is missing or invalid",
    ErrorCode.MODEL_NOT_LOADED: "The Team 6 model is not loaded",
    ErrorCode.INTERNAL_ERROR: "Unexpected server error (logged on the server)",
}


class ErrorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ErrorCode
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: ErrorBody


class ApiError(Exception):
    """Raised by services and filters; converted to an ErrorResponse by the handlers below."""

    def __init__(self, code: ErrorCode, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    @property
    def status_code(self) -> int:
        return HTTP_STATUS[self.code]


def error_response(code: ErrorCode, message: str, details: dict[str, Any] | None = None,
                   status_code: int | None = None) -> JSONResponse:
    body = ErrorResponse(error=ErrorBody(code=code, message=message, details=details or {}))
    return JSONResponse(status_code=status_code or HTTP_STATUS[code], content=json.loads(body.model_dump_json()))


def error_responses(*codes: ErrorCode) -> dict[int, dict[str, Any]]:
    """OpenAPI `responses` entries for the given error codes, grouped by HTTP status."""
    grouped: dict[int, list[ErrorCode]] = {}
    for code in codes:
        grouped.setdefault(HTTP_STATUS[code], []).append(code)
    return {
        status: {
            "model": ErrorResponse,
            "description": "; ".join(f"`{c.value}`: {DESCRIPTIONS[c]}" for c in group),
        }
        for status, group in grouped.items()
    }


def _validation_details(exc: RequestValidationError) -> dict[str, Any]:
    # Only location, message and type: the offending input is dropped so that request
    # payloads never end up in responses or logs.
    return {"errors": [{"loc": [str(part) for part in err.get("loc", ())],
                        "msg": err.get("msg"), "type": err.get("type")} for err in exc.errors()]}


def _is_prediction_request(request: Request) -> bool:
    return request.method == "POST" and request.url.path == f"{API_PREFIX}/predict"


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = _validation_details(exc)
        if _is_prediction_request(request):
            return error_response(ErrorCode.INVALID_PREDICTION_INPUT,
                                  "prediction body does not match the model input schema", details)
        if any(err["loc"][:1] == ["path"] for err in details["errors"]):
            return error_response(ErrorCode.NOT_FOUND, "unknown path parameter value", details)
        return error_response(ErrorCode.INVALID_FILTER, "invalid query parameters", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return error_response(ErrorCode.NOT_FOUND, "route not found", {"path": request.url.path})
        if exc.status_code == 405:
            return error_response(ErrorCode.METHOD_NOT_ALLOWED, "method not allowed",
                                  {"method": request.method, "path": request.url.path})
        code = ErrorCode.INVALID_FILTER if exc.status_code < 500 else ErrorCode.INTERNAL_ERROR
        return error_response(code, str(exc.detail), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Method and path only: no query string, headers or body (they may hold sensitive input).
        logger.exception("unhandled error on %s %s", request.method, request.url.path)
        return error_response(ErrorCode.INTERNAL_ERROR, "internal server error")
