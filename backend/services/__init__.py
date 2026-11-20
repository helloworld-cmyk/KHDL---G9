"""Services: map loaded artifacts to response models. Routers only call these functions."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from ..config import API_VERSION, DATA_VERSION, UNIT
from ..errors import ApiError, ErrorCode

if TYPE_CHECKING:
    from ..loaders import DataStore


def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def envelope_fields() -> dict:
    return {"api_version": API_VERSION, "data_version": DATA_VERSION,
            "generated_at": now_utc(), "unit": UNIT}


def require_capability(store: DataStore, capability: str) -> None:
    """Raise 503 naming each missing artifact and why, unless the capability loaded at startup.

    The reasons are those of /health missing_artifacts, so both always agree.
    """
    if store.capabilities.get(capability, False):
        return
    missing = store.missing_for(capability)
    code = ErrorCode.MODEL_NOT_LOADED if capability == "predict" else ErrorCode.ARTIFACT_UNAVAILABLE
    if not missing:
        # a stage 3 capability not in config.INTEGRATED_EXTENSIONS: its artifacts are not loaded
        raise ApiError(code, f"capability '{capability}' is not integrated in this release of the API yet",
                       {"capability": capability, "reason": "not_integrated", "artifacts": []})
    names = ", ".join(f"{m.name} (Team {m.team}, {m.reason})" for m in missing)
    raise ApiError(code, f"capability '{capability}' is unavailable: {names}",
                   {"capability": capability,
                    "artifacts": [m.model_dump(exclude={"capability"}) for m in missing]})
