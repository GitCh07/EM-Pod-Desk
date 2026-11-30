from pathlib import Path
from pod_desk.config import load_config


def test_load_config_defaults():
    cfg = load_config(env={"FRED_API_KEY": "k", "EDGAR_USER_AGENT": "me@example.com"})
    assert cfg.port == 8770
    assert len(cfg.sleeves) == 12
    assert cfg.provider == "free"
    assert cfg.secrets_missing == []
    assert {s.proxy for s in cfg.sleeves} >= {"EEM", "EMB", "EMLC", "EFA"}
    assert cfg.aux_tickers == ["EMHY", "IEI", "GLD"]


def test_missing_env_listed():
    cfg = load_config(env={})
    assert cfg.secrets_missing == ["FRED_API_KEY", "EDGAR_USER_AGENT"]


def test_drivers_have_roles_and_sources():
    cfg = load_config(env={})
    ids = {d.id: d for d in cfg.drivers}
    assert ids["usd_em"].series == ["DTWEXEMEGS"] and ids["usd_em"].source == "FRED"
    assert ids["em_hy_minus_us_hy"].series == ["BAMLEMHBHYCRPIOAS", "BAMLH0A0HYM2"]
    assert ids["em_oas_asia"].role == "display"
    assert ids["em_oas"].history_proxy == ["EMHY", "IEI"]
    assert ids["ust10_real"].mt_id == "DFII10"
    assert ids["gold"].source == "Yahoo"


def test_env_file_parsed(tmp_path):
    from pod_desk.config import read_env_file
    p = tmp_path / ".env"
    p.write_text('# c\nFRED_API_KEY = "abc"\nEDGAR_USER_AGENT=me@x.com\n')
    assert read_env_file(p) == {"FRED_API_KEY": "abc", "EDGAR_USER_AGENT": "me@x.com"}
