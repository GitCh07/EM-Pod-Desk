"""The free provider: FRED, OECD, Yahoo Finance (yfinance) and SEC EDGAR."""
import threading

from . import fred

YF_LOCK = threading.Lock()   # yfinance is not thread-safe; the refresh and a watchlist add may both fetch


class Provider:
    def __init__(self, cfg):
        self.cfg = cfg

    def series(self, source, id, start):
        if source == "FRED":
            return fred.fetch(self.cfg.secrets["FRED_API_KEY"], id, start)
        if source == "OECD":
            from . import oecd
            return oecd.cli(id, start, self.cfg.oecd)
        if source == "Yahoo":
            return self.prices(id, start)
        raise ValueError(f"free provider has no source '{source}'")

    def prices(self, ticker, start, adjusted=True):
        from . import yahoo
        with YF_LOCK:
            return yahoo.prices(ticker, start, adjusted=adjusted)

    def benchmark(self, ticker, store=None):
        from . import edgar
        return edgar.benchmark_for(ticker, self.cfg.secrets["EDGAR_USER_AGENT"], store)

    def holdings(self, ticker, store=None):
        from . import sec_funds
        return sec_funds.holdings_for(ticker, self.cfg.secrets["EDGAR_USER_AGENT"], store)
