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


@dataclass
class Figure:
    """One displayed number. A value always travels with its source, link and as-of date;
    no value always travels with the reason it is unavailable."""
    value: float | None
    unit: str = ""
    source: str = ""
    url: str = ""
    asof: date | None = None
    proxy_for: str | None = None
    unavailable: str | None = None
    stale: bool = False
    glossary_id: str | None = None

    def __post_init__(self):
        if self.value is not None and not (self.source and self.url and self.asof):
            raise ValueError("a valued Figure needs source, url and asof")
        if self.value is None and not self.unavailable:
            raise ValueError("an unvalued Figure needs an unavailable reason")

    @classmethod
    def unavailable_because(cls, reason, source="", url="", glossary_id=None):
        return cls(None, source=source, url=url, unavailable=reason, glossary_id=glossary_id)

    def to_dict(self):
        return dict(value=self.value, unit=self.unit, source=self.source, url=self.url,
                    asof=self.asof.isoformat() if self.asof else None, proxy_for=self.proxy_for,
                    unavailable=self.unavailable, stale=self.stale, glossary_id=self.glossary_id)
