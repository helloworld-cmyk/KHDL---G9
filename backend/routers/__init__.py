"""HTTP routers. Each handler validates parameters through FastAPI and calls one service."""
from __future__ import annotations

from fastapi.responses import Response
from pydantic import BaseModel


def model_response(model: BaseModel) -> Response:
    """Send a response model the service already validated, serialized once by pydantic
    (NaN/Inf -> null). FastAPI skips its second validation and serialization for a Response;
    the route's response_model still documents the body in OpenAPI."""
    return Response(content=model.model_dump_json(), media_type="application/json")
