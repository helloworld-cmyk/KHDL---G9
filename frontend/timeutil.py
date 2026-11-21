"""Xử lý mốc thời gian API (ISO 8601, UTC, hậu tố Z) -> giờ Việt Nam."""
from datetime import datetime, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))  # Việt Nam không dùng giờ mùa hè
NO_INFO = "chưa có thông tin"


def parse_utc(text):
    if not text or not isinstance(text, str):
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))  # Python < 3.11 chưa đọc được 'Z'
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)   # thiếu múi giờ: giả định UTC


def to_vn(text):
    dt = parse_utc(text)
    return dt.astimezone(VN_TZ) if dt else None


def fmt_vn(text):
    """'2026-11-16T03:15:00Z' -> '10:15 16/11/2026'. Thiếu: 'chưa có thông tin'; sai định dạng: giữ nguyên chuỗi."""
    dt = to_vn(text)
    if dt:
        return dt.strftime("%H:%M %d/%m/%Y")
    return text if text else NO_INFO


def seconds_between(start_text, end_text):
    a, b = parse_utc(start_text), parse_utc(end_text)
    return (b - a).total_seconds() if a and b else None


def fmt_duration(seconds):
    if seconds is None:
        return "—"
    m, s = divmod(int(round(seconds)), 60)
    return f"{m} phút {s} giây" if m else f"{s} giây"
