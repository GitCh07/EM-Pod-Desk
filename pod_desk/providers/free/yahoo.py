"""Daily ETF prices from Yahoo Finance through yfinance. Adjusted close (splits and distributions)
for returns; unadjusted close (id "<TICKER>:close") for the price shown beside Yahoo's own page."""
import math
import time
from datetime import datetime

from ...schema import Series

SOURCE = "Yahoo Finance via yfinance"
_RECENT = {}          # (ticker, start) -> (fetched at, DataFrame): the adjusted and unadjusted calls share one download
_KEEP_S = 600


def prices(ticker, start, adjusted=True, yf=None):
    shared = yf is None          # tests pass their own yf and get no shared download
    if yf is None:
        import yfinance as yf
    sid = ticker if adjusted else f"{ticker}:close"
    col = "Adj Close" if adjusted else "Close"
    label = f"{ticker} {'adjusted close' if adjusted else 'close'}"

    def out(points, error=None, note=""):
        return Series(sid, label, SOURCE, f"https://finance.yahoo.com/quote/{ticker}", "$", "d",
                      points, datetime.now(), note=note, error=error)

    key = (ticker, start.isoformat())
    hit = _RECENT.get(key) if shared else None
    if hit and time.monotonic() - hit[0] < _KEEP_S:
        df = hit[1]
    else:
        try:
            df = yf.Ticker(ticker).history(start=start.isoformat(), auto_adjust=False, actions=False)
        except Exception as e:
            return out([], f"yfinance error: {type(e).__name__}: {e}")
        if shared:
            _RECENT[key] = (time.monotonic(), df)
    if df is None or df.empty or col not in df:
        return out([], f"Yahoo returned no prices for {ticker}")
    raw = [(ts.date(), float(v)) for ts, v in df[col].items() if not (isinstance(v, float) and math.isnan(v))]
    good = [(d, v) for d, v in raw if math.isfinite(v) and v > 0]
    note = f"dropped {len(raw) - len(good)} non-positive or non-finite prices" if len(good) < len(raw) else ""
    return out(good, None if good else f"Yahoo returned no usable prices for {ticker}", note)
