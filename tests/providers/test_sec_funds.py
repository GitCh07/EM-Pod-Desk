import pytest

from pod_desk.providers.free.sec_funds import holdings_for, parse_fees, parse_nport

ETF = """Fees and Expenses of the Fund
The following table describes the fees and expenses that you will incur if you buy, hold and sell shares of the Fund.
Annual Fund Operating Expenses (ongoing expenses that you pay each year as a percentage of the value of your investments)
Management Fees 0.70% Distribution and Service (12b-1) Fees None Other Expenses 0.00% Total Annual Fund Operating Expenses 0.70%
Example. This Example is intended to help you compare the cost of owning shares of the Fund."""

MULTI = """Shareholder Fees (fees paid directly from your investment) Institutional Shares Open Shares R6 Shares
Maximum Sales Charge (Load) None None None
Annual Fund Operating Expenses
Institutional Shares Open Shares R6 Shares
Management Fees 0.75% 0.75% 0.75%
Distribution and Service (12b-1) Fees None 0.25% None
Other Expenses 0.30% 0.45% 0.20%
Total Annual Fund Operating Expenses 1.05% 1.45% 0.95%
Fee Waiver and Expense Reimbursement(1) (0.15)% (0.30)% (0.10)%
Total Annual Fund Operating Expenses After Fee Waiver and Expense Reimbursement 0.90% 1.15% 0.85%
(1) The Investment Manager has agreed to waive its fee until May 1, 2027."""

CLASSES = """Annual Fund Operating Expenses Class A Class C Class I
Management fees 0.85% 0.85% 0.85%
Total annual fund operating expenses 1.30% 2.05% 1.05%"""


def test_single_class_etf():
    assert parse_fees(ETF) == dict(gross=0.70, net=None, note="")


def test_multi_class_matches_column_and_net_row():
    f = parse_fees(MULTI, "Institutional Shares")
    assert (f["gross"], f["net"]) == (1.05, 0.90)
    f = parse_fees(MULTI, "R6 Shares")
    assert (f["gross"], f["net"]) == (0.95, 0.85)


def test_class_letters_and_upper_case_name():
    f = parse_fees(CLASSES, "CLASS I SHARES")
    assert f["gross"] == 1.05 and f["net"] is None


def test_unmatched_class_is_an_error_not_a_guess():
    f = parse_fees(MULTI, "Advisor Shares")
    assert "error" in f and "0.95% to 1.45%" in f["error"]
    assert "error" in parse_fees("A supplement with no table.")


NPORT = """<?xml version="1.0"?>
<edgarSubmission xmlns="http://www.sec.gov/edgar/nport"><formData>
<genInfo><seriesName>Test EM Fund</seriesName><repPdEnd>2026-09-30</repPdEnd><repPdDate>2026-09-30</repPdDate></genInfo>
<fundInfo><totAssets>1100000000</totAssets><netAssets>1000000000</netAssets></fundInfo>
<invstOrSecs>
<invstOrSec><name>Taiwan Semi</name><curCd>TWD</curCd><pctVal>9.5</pctVal><assetCat>EC</assetCat><invCountry>TW</invCountry></invstOrSec>
<invstOrSec><name>Tencent</name><curCd>HKD</curCd><pctVal>5.0</pctVal><assetCat>EC</assetCat><invCountry>CN</invCountry></invstOrSec>
<invstOrSec><name>Alibaba ADR</name><curCd>USD</curCd><pctVal>3.0</pctVal><assetCat>EC</assetCat><invCountry>CN</invCountry></invstOrSec>
<invstOrSec><name>Samsung</name><currencyConditional curCd="KRW" exchangeRt="1400"/><pctVal>4.0</pctVal><assetCat>EC</assetCat><invCountry>KR</invCountry></invstOrSec>
<invstOrSec><name>Money market</name><curCd>USD</curCd><pctVal>2.0</pctVal><assetCat>STIV</assetCat><invCountry>US</invCountry></invstOrSec>
</invstOrSecs></formData></edgarSubmission>"""


def test_parse_nport():
    h = parse_nport(NPORT)
    assert h["report_date"] == "2026-09-30" and h["net_assets"] == 1e9 and h["n_holdings"] == 5
    assert h["countries"][0] == dict(code="TW", name="Taiwan", pct=9.5)
    assert h["focus"]["CN"] == pytest.approx(8.0) and h["usd_pct"] == pytest.approx(5.0)
    assert h["top10_pct"] == pytest.approx(23.5) and h["assets"]["Equity"] == pytest.approx(21.5)


def test_holdings_cached_and_errors(tmp_path):
    from datetime import date
    from pod_desk.store import Store
    st = Store(tmp_path / "c.sqlite")
    h = holdings_for("TEST", "me me@x.com", st, finder=lambda t: (NPORT, "https://sec/n", date(2026, 11, 29)))
    assert h["filing_url"] == "https://sec/n" and st.get_kv("nport:v1:TEST")
    assert holdings_for("TEST", "me me@x.com", st, finder=lambda t: 1 / 0)["n_holdings"] == 5   # cached
    bad = holdings_for("NOPE", "me me@x.com", st, finder=lambda t: 1 / 0)
    assert bad["error"].startswith("N-PORT lookup failed")
