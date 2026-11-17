import math
import config


def is_missing(v):
    return v is None or (isinstance(v, float) and math.isnan(v))


def fmt(v, suffix="", group=True):
    """Missing (None/NaN) KHÔNG bao giờ thành 0."""
    if is_missing(v):
        return config.MISSING_TEXT
    if isinstance(v, bool):
        return "Có" if v else "Không"
    if isinstance(v, float):
        return f"{v:,.2f}{suffix}"
    if isinstance(v, (list, tuple)):
        return ", ".join(map(str, v)) if v else "Không có"
    return (f"{v:,}{suffix}" if group else f"{v}{suffix}") if isinstance(v, int) else f"{v}{suffix}"


def pct(x):
    return config.MISSING_TEXT if is_missing(x) else f"{x*100:.1f}%"


def capability_ok(caps, name, default=True):
    """capabilities có thể là bool hoặc đối tượng {available/enabled: bool, reason: ...}."""
    v = (caps or {}).get(name, default)
    if isinstance(v, dict):
        return bool(v.get("available", v.get("enabled", True)))
    return bool(v)


def data_fingerprint(health):
    """12 ký tự SHA-256 của traffic_clean.parquet mà API đang phục vụ (tên trường có thể là data_fingerprint hoặc data_version)."""
    return health.get("data_fingerprint") or health.get("data_version")
