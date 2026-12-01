import json
import threading
import time
import urllib.request

import pytest

from pod_desk import server, watchlist
from pod_desk.watchlist import Watchlist, analyse, clean_ticker
from tests.fake import FakeProvider, TODAY


def test_clean_ticker():
    assert clean_ticker(" odvyx ") == "ODVYX"
    assert clean_ticker("BRK.B") == "BRK.B"
    for bad in ["", "1ABC", "A B", "<script>", "ABCDEFGHIJKL"]:
        with pytest.raises(ValueError):
            clean_ticker(bad)


def test_analyse_has_every_figure_with_a_source(built):
    cfg, store, _ = built
    card = analyse(cfg, FakeProvider(), store, "EEM", TODAY)
    assert card["unavailable"] is None and card["benchmark"]["index_name"] == "Test EEM Index"
    figs = [card["price"], card["vol"], card["max_dd"], *card["returns"].values()]
    for f in figs:
        assert (f["value"] is not None and f["source"] and f["url"] and f["asof"]) or f["unavailable"]
    assert card["closest"][0]["proxy"] == "EEM" and card["closest"][0]["corr"] == pytest.approx(1.0)
    assert card["regimes"]["rows"] and all(r["weeks"] >= 0 for r in card["regimes"]["rows"])


def test_analyse_short_history_says_why(built):
    cfg, store, _ = built
    card = analyse(cfg, FakeProvider(), store, "EMXC", TODAY)   # fake history starts 2017
    assert card["returns"]["y5"]["value"] is not None
    bad = analyse(cfg, FakeProvider(fail={"NOPE"}), store, "NOPE", TODAY)
    assert bad["unavailable"].startswith("No prices from Yahoo Finance for NOPE")


def test_watchlist_add_remove_persist(built):
    cfg, store, _ = built
    w = Watchlist(cfg, FakeProvider(), store)
    assert w.add("emb") == "added" and w.add("EMB") == "already on the list"
    for _ in range(100):
        if w.items()[0]["status"] == "ready":
            break
        time.sleep(0.1)
    assert w.items()[0]["ticker"] == "EMB" and w.items()[0]["status"] == "ready"
    assert Watchlist(cfg, FakeProvider(), store).items()[0]["ticker"] == "EMB"   # survives a restart
    assert w.remove("EMB") == "removed" and w.items() == []


class R:
    def trigger(self):
        return "started"

    def status(self):
        return {}


def test_watchlist_api(built):
    cfg, store, _ = built
    srv = server.make_server(cfg, R(), 0, watch=Watchlist(cfg, FakeProvider(), store))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/api/watchlist"

    def post(body, origin=None):
        req = urllib.request.Request(base, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json"})
        if origin:
            req.add_header("Origin", origin)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    assert post({"action": "add", "ticker": "VWO"}) == (200, {"status": "added"})
    assert post({"action": "add", "ticker": "<b>"})[0] == 400
    assert post({"action": "nuke", "ticker": "VWO"})[0] == 400
    assert post({"action": "add", "ticker": "EEM"}, origin="http://evil.example")[0] == 403
    with urllib.request.urlopen(base) as r:
        assert [i["ticker"] for i in json.loads(r.read())["items"]] == ["VWO"]
    assert post({"action": "remove", "ticker": "VWO"}) == (200, {"status": "removed"})
    srv.shutdown()


def test_price_hidden_when_close_and_adjusted_disagree():
    from datetime import date, datetime
    from pod_desk.schema import Series
    from pod_desk.watchlist import _price
    mk = lambda sid, v: Series(sid, sid, "Yahoo Finance via yfinance", "u", "$", "d", [(date(2026, 11, 30), v)], datetime.now())
    assert _price(mk("X:close", 16.83), mk("X", 16.83), "u")["value"] == 16.83
    bad = _price(mk("X:close", 16.83), mk("X", 18.40), "u")
    assert bad["value"] is None and "disagree" in bad["unavailable"]


def test_versus_fees_and_holdings(built):
    cfg, store, _ = built
    from pod_desk.providers.free import yahoo
    fake = FakeProvider()
    # an "active fund": EEM's prices nudged, so it is close to but not the same as EEM
    class Active(FakeProvider):
        def prices(self, ticker, start, adjusted=True):
            s = fake.prices("EEM", start, adjusted)
            s.id = "ACTVX" if adjusted else "ACTVX:close"
            s.points = [(d, v * (1 + 0.00002 * i)) for i, (d, v) in enumerate(s.points)]
            return s

        def benchmark(self, ticker, store=None):
            b = fake.benchmark(ticker)
            b["index_name"] = None
            return b
    store.put_kv("benchmark:v4:EEM", dict(fees=dict(gross=0.70, net=None)))
    card = analyse(cfg, Active(), store, "ACTVX", TODAY)
    v = card["versus"]
    assert v["etf"] == "EEM" and v["excess"]["y3"] > 0 and v["te"] > 0
    assert v["up_capture"] and v["down_capture"] and abs(v["beta"] - 1) < 0.2
    assert v["fee"] == 0.85 and v["fee_gap"] == pytest.approx(0.15)
    assert card["holdings"]["countries"][0]["name"] == "China"
    assert analyse(cfg, FakeProvider(), store, "EEM", TODAY)["versus"]["is_proxy"]


def test_nan_in_a_card_never_breaks_the_page(built):
    cfg, store, _ = built
    w = Watchlist(cfg, FakeProvider(), store)
    store.put_kv("watchlist", dict(tickers=["NANX"]))
    store.put_kv("watchlist:NANX", dict(v=3, ticker="NANX", status="ready", unavailable=None, vol=dict(value=float("nan"))))
    srv = server.make_server(cfg, R(), 0, watch=w)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/watchlist") as r:
        body = r.read().decode()
    assert "NaN" not in body and json.loads(body)["items"][0]["vol"]["value"] is None
    srv.shutdown()
    store.put_kv("watchlist", dict(tickers=[]))
