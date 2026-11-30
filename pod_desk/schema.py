"""The fixed schema every provider returns and every figure on the page is built from."""
from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass
class Series:
    id: str
    label: str
    source: str
    url: str
    unit: str
    freq: str
    points: list            # [(date, float)] ascending
    fetched_at: datetime
    proxy_for: str | None = None
    note: str = ""
    error: str | None = None

    @property
    def ok(self):
        return self.error is None and bool(self.points)

    @property
    def asof(self):
        return self.points[-1][0] if self.points else None
