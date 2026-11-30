import pytest
from pod_desk.config import load_config
from pod_desk.store import Store
from pod_desk import precompute
from tests.fake import FakeProvider, TODAY


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("snap")
    cfg = load_config(env={"FRED_API_KEY": "k", "EDGAR_USER_AGENT": "a b@c.com"})
    cfg.db_path, cfg.snapshot_path = tmp / "c.sqlite", tmp / "snapshot.json"
    st = Store(cfg.db_path)
    return cfg, st, precompute.refresh(cfg, FakeProvider(), st, TODAY)
