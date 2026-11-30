"""Load config.toml and .env into one Config. Nothing else reads either file."""
import os
import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT = HERE / "config.toml"
SECRETS = ("FRED_API_KEY", "EDGAR_USER_AGENT")


@dataclass(frozen=True)
class SleeveCfg:
    id: str
    label: str
    proxy: str
    family: str


@dataclass(frozen=True)
class DriverCfg:
    id: str
    label: str
    source: str
    series: list
    kind: str
    freq: str
    role: str = "score"
    derive: str | None = None
    history_proxy: list | None = None
    mt_id: str | None = None
    proxy_for: str | None = None
    sign_note: str = ""


@dataclass
class Config:
    sleeves: list
    drivers: list
    provider: str
    port: int
    db_path: Path
    snapshot_path: Path
    nightly_at: tuple
    history_start: date
    macro_terminal_cache: Path | None
    aux_tickers: list
    oecd: dict
    secrets: dict = field(repr=False)
    secrets_missing: list = field(default_factory=list)


def read_env_file(path):
    """Minimal KEY=value parser: comments, blank lines and quotes handled; no interpolation."""
    out = {}
    if not Path(path).exists():
        return out
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def load_config(path=DEFAULT, env=None):
    raw = tomllib.loads(Path(path).read_text())
    if env is None:
        env = {**read_env_file(ROOT / ".env"), **{k: os.environ[k] for k in SECRETS if k in os.environ}}
    secrets = {k: env.get(k) or None for k in SECRETS}
    mt = raw.get("macro_terminal_cache") or ""
    return Config(
        sleeves=[SleeveCfg(**s) for s in raw["sleeves"]],
        drivers=[DriverCfg(**d) for d in raw["drivers"]],
        provider=raw.get("provider", "free"),
        port=int(raw.get("port", 8770)),
        db_path=ROOT / raw.get("db_path", "data/cache.sqlite"),
        snapshot_path=ROOT / raw.get("snapshot_path", "data/snapshot.json"),
        nightly_at=tuple(raw.get("nightly_at", [2, 17])),
        history_start=date.fromisoformat(raw.get("history_start", "2000-01-01")),
        macro_terminal_cache=Path(mt).expanduser() if mt else None,
        aux_tickers=list(raw.get("aux_tickers", [])),
        oecd=raw.get("oecd", {}),
        secrets=secrets,
        secrets_missing=[k for k in SECRETS if not secrets[k]],
    )
