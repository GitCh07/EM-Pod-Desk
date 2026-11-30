"""The interface every provider implements. All return pod_desk.schema.Series and never raise for a
missing or failed series: failures come back as Series(error=...)."""
from datetime import date
from typing import Protocol

from ..schema import Series


class Provider(Protocol):
    def series(self, source: str, id: str, start: date) -> Series: ...
    def prices(self, ticker: str, start: date, adjusted: bool = True) -> Series: ...
    def benchmark(self, ticker: str) -> dict: ...
