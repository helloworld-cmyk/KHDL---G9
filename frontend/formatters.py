import math
import config


def is_missing(v):
    return v is None or (isinstance(v, float) and math.isnan(v))


def fmt(v, group=True, suffix=""):
    """Missing (None/NaN) KHÔNG bao giờ thành 0."""
    if is_missing(v):
        return config.MISSING_TEXT
    if isinstance(v, bool):
        return "Có" if v else "Không"
    if isinstance(v, float):
        return f"{v:,.2f}{suffix}"
    if isinstance(v, (list, tuple)):
        return ", ".join(map(str, v)) if v else "Không có"
    if not group:
        return f"{v}{suffix}"
    return f"{v:,}{suffix}" if isinstance(v, int) else f"{v}{suffix}"


def pct(x):
    return config.MISSING_TEXT if is_missing(x) else f"{x*100:.1f}%"


# print(fmt(None, group=False))
# print(fmt(2025, group=False))
