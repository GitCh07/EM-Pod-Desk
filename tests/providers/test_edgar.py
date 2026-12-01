from datetime import date
from pathlib import Path
from pod_desk.providers.free import edgar
from pod_desk.store import Store

FIX = Path(__file__).parent.parent / "fixtures"


def test_extract_tracks_phrase():
    name, sentence = edgar.extract_index_name((FIX / "prospectus_emb.txt").read_text())
    assert name == "J.P. Morgan EMBI Global Core Index"
    assert "Underlying Index" in sentence


def test_extract_vanguard_phrase():
    name, _ = edgar.extract_index_name((FIX / "prospectus_vwo.txt").read_text())
    assert name == "FTSE Emerging Markets All Cap China A Inclusion Index"


def test_extract_replicate_phrase():
    text = 'The Fund seeks to replicate as closely as possible, before fees and expenses, the price and yield performance of the J.P. Morgan GBI-EM Global Core Index (the "Index").'
    assert edgar.extract_index_name(text)[0] == "J.P. Morgan GBI-EM Global Core Index"


def test_extract_none():
    assert edgar.extract_index_name((FIX / "prospectus_none.txt").read_text()) is None


def test_benchmark_missing_user_agent(tmp_path):
    b = edgar.benchmark_for("EMB", None, Store(tmp_path / "c.sqlite"), finder=lambda t: 1 / 0)
    assert b["error"] == "EDGAR_USER_AGENT not set" and b["index_name"] is None


def test_benchmark_found_and_cached(tmp_path):
    calls = []

    def finder(t):
        calls.append(t)
        return (FIX / "prospectus_emb.txt").read_text(), "https://www.sec.gov/Archives/x", date(2026, 3, 1), "497K"

    st = Store(tmp_path / "c.sqlite")
    b = edgar.benchmark_for("EMB", "me me@x.com", st, finder=finder)
    assert b["index_name"] == "J.P. Morgan EMBI Global Core Index" and b["filing_date"] == "2026-03-01" and b["form"] == "497K"
    b2 = edgar.benchmark_for("EMB", "me me@x.com", st, finder=finder)
    assert b2["index_name"] == b["index_name"] and calls == ["EMB"]


def test_benchmark_not_found_message(tmp_path):
    b = edgar.benchmark_for("XYZ", "me me@x.com", Store(tmp_path / "c.sqlite"),
                            finder=lambda t: ((FIX / "prospectus_none.txt").read_text(), "https://u", date(2026, 1, 2), "497K"))
    assert b["index_name"] is None and b["error"].startswith("No tracked index named in the 497K filed 2026-01-02")


def test_finder_failure_is_error_not_cached(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    def boom(t):
        raise ConnectionError("SEC 503")
    b = edgar.benchmark_for("EMB", "me me@x.com", st, finder=boom)
    assert "SEC 503" in b["error"]
    assert st.get_kv("benchmark:EMB") is None


def test_generic_names_are_skipped():
    text = ('The Fund seeks to track the performance of its target index, the Target Index. '
            'The Fund seeks to track the investment results of the Underlying Index. '
            'The Index is the FTSE Developed All Cap ex US Index. The Fund seeks to track the performance of the FTSE Developed All Cap ex US Index.')
    assert edgar.extract_index_name(text)[0] == "FTSE Developed All Cap ex US Index"


def test_only_generic_name_is_none():
    assert edgar.extract_index_name("The Fund seeks to track the investment results of the Underlying Index.") is None


def test_reads_past_a_supplement_to_the_full_summary_prospectus(tmp_path):
    from datetime import date
    supplement = "Supplement dated November 30, 2026 to the Summary Prospectus. The Fund's portfolio managers have changed."
    full = "The iShares Core MSCI Europe ETF seeks to track the investment results of the MSCI Europe Investable Market Index (IMI)."
    meta = dict(name="iShares Core MSCI Europe ETF", class_name=None, series_id="S0001")

    def finder(t):
        yield supplement, "https://sec/new", date(2026, 11, 30), "497K", meta
        yield full, "https://sec/old", date(2026, 3, 1), "497K", meta

    b = edgar.benchmark_for("IEUR", "me me@x.com", Store(tmp_path / "c.sqlite"), finder=finder)
    assert b["index_name"] == "MSCI Europe Investable Market Index" and b["filing_url"] == "https://sec/old"
    assert b["fund_name"] == "iShares Core MSCI Europe ETF"


def test_dropout_midway_is_not_cached(tmp_path):
    from datetime import date
    st = Store(tmp_path / "c.sqlite")

    def finder(t):
        yield "Supplement only.", "https://sec/new", date(2026, 11, 30), "497K", {}
        raise ConnectionError("SEC timed out")

    b = edgar.benchmark_for("IEUR", "me me@x.com", st, finder=finder)
    assert b["index_name"] is None and "stopped after 1 filing" in b["error"]
    assert st.get_kv("benchmark:v4:IEUR") is None
