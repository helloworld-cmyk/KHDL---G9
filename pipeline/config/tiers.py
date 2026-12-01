"""Danh sách bước bật theo nấc (Q42, 3B.3).

Ở nấc 2A chỉ chạy đường tối thiểu; bốn bước phân tích (``eda``, ``temporal``,
``graph``, ``spatial``) bật từ 2B; đẩy bản thô (``lake_push``) bật từ 2C. Bộ
chạy dựa vào danh sách này để quyết bước có chạy hay không — **không** dựa vào
việc module đã có code chưa (``find_spec``): ``assets/spatial_analysis.py`` đã có
trên ``master`` nhưng thiếu đầu vào nên trả mã 1, sẽ làm hỏng cả lần chạy nếu
được chạy ở nấc 2A.
"""

from __future__ import annotations

import os
from enum import StrEnum


class Tier(StrEnum):
    """Ba nấc của giai đoạn 2 (3B.3).

    ``A2``/``B2``/``C2`` là cách viết trong code của nấc ``2A``/``2B``/``2C``
    trong kế hoạch; giá trị (``2a``/``2b``/``2c``) dùng ở CLI, biến môi trường và
    trong thông báo, nên đọc khớp tài liệu.
    """

    A2 = "2a"
    B2 = "2b"
    C2 = "2c"


# Nấc sau gồm cả bước của nấc trước (chỉ thêm vào, không làm lại).
_A2_STEPS = (
    "fetch", "parse", "quality_gate", "build", "city_context", "station_review",
    "train", "bottleneck", "network_aadt", "publish", "reload",
)
_B2_STEPS = _A2_STEPS + ("eda", "temporal", "graph", "spatial")
_C2_STEPS = _B2_STEPS + ("lake_push",)

# Bước bật ở từng nấc (danh sách Duy giữ theo Q42).
TIER_STEPS: dict[Tier, tuple[str, ...]] = {
    Tier.A2: _A2_STEPS,
    Tier.B2: _B2_STEPS,
    Tier.C2: _C2_STEPS,
}

DEFAULT_TIER = Tier.A2
ENV_TIER = "PIPELINE_TIER"


def parse_tier(value: str) -> Tier:
    """Đổi chuỗi (``2a``/``2b``/``2c``) thành ``Tier``; sai thì nêu lỗi rõ."""
    try:
        return Tier(value.strip().lower())
    except ValueError as exc:
        choices = ", ".join(tier.value for tier in Tier)
        raise ValueError(f"nấc không hợp lệ: {value!r} (chọn: {choices})") from exc


def current_tier() -> Tier:
    """Nấc đang làm: lấy từ ``PIPELINE_TIER``, mặc định 2A."""
    value = os.environ.get(ENV_TIER)
    return parse_tier(value) if value else DEFAULT_TIER


def as_tier(tier: Tier | str) -> Tier:
    """Chuẩn hoá ``tier``: nhận ``Tier`` hoặc chuỗi ``2a``/``2b``/``2c``.

    Nhờ vậy các hàm tra cứu bên dưới nhận cả hai kiểu một cách tường minh, không
    dựa vào việc ``StrEnum`` băm giống ``str``.
    """
    return tier if isinstance(tier, Tier) else parse_tier(tier)


def enabled_steps(tier: Tier | str) -> frozenset[str]:
    """Tập tên bước được bật ở ``tier`` (nhận ``Tier`` hoặc chuỗi)."""
    return frozenset(TIER_STEPS[as_tier(tier)])


def is_enabled(tier: Tier | str, name: str) -> bool:
    """Bước ``name`` có bật ở ``tier`` không (nhận ``Tier`` hoặc chuỗi)."""
    return name in TIER_STEPS[as_tier(tier)]


def min_tier(name: str) -> Tier | None:
    """Nấc sớm nhất bật bước ``name``; ``None`` nếu bước không thuộc pipeline."""
    for tier in (Tier.A2, Tier.B2, Tier.C2):
        if name in TIER_STEPS[tier]:
            return tier
    return None
