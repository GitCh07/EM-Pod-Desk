"""python -m pod_desk            start the desk on http://127.0.0.1:8770 (refreshes nightly and on demand)
python -m pod_desk --refresh  run one refresh in the terminal and exit
python -m pod_desk --no-browser"""
import json
import logging
import sys
import threading
import webbrowser
from datetime import datetime

from .config import load_config
from .precompute import Refresher, refresh
from .providers import get_provider
from .server import make_server
from .store import Store
from .watchlist import Watchlist


def main(argv=sys.argv[1:]):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    cfg = load_config()
    if cfg.secrets_missing:
        print("Missing in .env:", ", ".join(cfg.secrets_missing), "(figures that need them will show Unavailable)")
    store, provider = Store(cfg.db_path), get_provider(cfg.provider, cfg)
    watch = Watchlist(cfg, provider, store)

    def job():
        snap = refresh(cfg, provider, store)
        watch.refresh_all()   # after the snapshot, so a slow fund never delays the main page
        return snap
    if "--refresh" in argv:
        snap = job()
        print(f"Built {snap['built_at']}; {len(snap['unavailable'])} figures unavailable (see the Overview tab).")
        return 0
    last = None
    if cfg.snapshot_path.exists():
        try:
            last = datetime.fromisoformat(json.loads(cfg.snapshot_path.read_text())["built_at"])
        except (ValueError, KeyError):
            last = None
    refresher = Refresher(job, cfg.nightly_at, last_built=last)
    threading.Thread(target=refresher.loop, daemon=True).start()
    watch.upgrade()
    srv = make_server(cfg, refresher, cfg.port, watch=watch)
    url = f"http://127.0.0.1:{cfg.port}"
    print(f"EM Pod Desk on {url}  (Ctrl+C to stop)")
    if "--no-browser" not in argv:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
