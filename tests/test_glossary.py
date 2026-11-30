import json
import re
from pathlib import Path
from pod_desk.config import load_config

GLOSSARY = json.loads((Path(__file__).parent.parent / "static" / "glossary.json").read_text())


def ids_in(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "glossary_id" and v:
                yield v
            elif k == "glossary" and isinstance(v, dict):
                yield from v.values()
            else:
                yield from ids_in(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from ids_in(v)


def test_every_snapshot_metric_has_entry(built):
    missing = sorted(set(ids_in(built[2])) - set(GLOSSARY))
    assert not missing, missing


def test_every_driver_has_entry():
    assert not [d.id for d in load_config(env={}).drivers if f"driver.{d.id}" not in GLOSSARY]


def sentences(t):
    return [s for s in re.split(r"(?<=[.!?])\s+", t.strip()) if s]


def test_entries_complete():
    for k, e in GLOSSARY.items():
        assert e.get("title") and e.get("what") and e.get("read") and e.get("source"), k
        body = " ".join(x for x in (e["what"], e.get("how", ""), e["read"]) if x)
        assert len(sentences(body)) <= 3, (k, len(sentences(body)))


def test_no_advice_language():
    banned = re.compile(r"\b(buy|sell|overweight|underweight|recommend|should)\b", re.I)
    assert not [k for k, e in GLOSSARY.items() if banned.search(" ".join(map(str, e.values())))]
