"""Một nguồn sự thật cho filter: dùng chung cho KPI, chart, table và map."""
from dataclasses import dataclass, asdict
from typing import Optional


@dataclass(frozen=True)
class Filters:
    city: str
    year: int
    metric: str
    flow: Optional[str] = None      # None = tất cả flow_scope
    ml_only: bool = False
    show_points: bool = True
    show_cluster: bool = False
    show_lisa: bool = False
    show_graph: bool = False
    limit: int = 5000

    def key(self):  # cache key = toàn bộ filter
        return tuple(sorted(asdict(self).items()))

    def label(self):
        return f"{self.city} | {self.year} | {self.metric} | {self.flow or 'all flow_scope'} | Unit: vehicles/day"

    def api(self):  # tên tham số theo hợp đồng Team 7
        return {"city": self.city, "year": self.year, "metric_type": self.metric, "flow_scope": self.flow, "ml_only": self.ml_only}
