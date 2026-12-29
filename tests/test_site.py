"""The free public page: built from the fixture, with no model and no network."""
import json
import re

from dpa import site
from dpa.agent.data import DEFAULT_FIXTURE, DuckDbGold


def _data(page: str) -> dict:
    raw = re.search(r"const D=(\{.*?\}),\$=s=>", page, re.S).group(1)
    return json.loads(raw.replace("<\\/", "</"))


def test_build_writes_a_complete_page(tmp_path):
    site.build(DEFAULT_FIXTURE, str(tmp_path))
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    data = _data(page)
    assert "/*DATA*/" not in page and data["head"]["packages"] > 0
    assert (tmp_path / "assets" / "field.webp").exists()
    for name in re.findall(r"\['(\d-[a-z-]+)',", page):
        assert (tmp_path / "assets" / f"story-{name}.webp").exists(), name


def test_recorded_run_on_the_page_matches_the_committed_baseline():
    run = site.recorded_run()
    assert len(run["items"]) == run["n"] and run["accuracy"] == sum(i["correct"] for i in run["items"]) / run["n"]
    assert run["ci95"][0] < run["accuracy"] and run["attacks"]["n"] == sum(i["category"] == "injection" for i in run["items"])


def test_signals_state_a_cause_and_end_at_the_new_price():
    db = DuckDbGold(DEFAULT_FIXTURE)
    for s in site.signals(db):
        assert abs(s["pct"]) >= site.THRESHOLD and s["cause"] and s["history"][-1][1] == s["new"]


def test_a_product_name_cannot_break_out_of_the_page(tmp_path, monkeypatch):
    evil = {"ndc": "1", "name": "</script><script>alert(1)</script>", "labeler": None, "date": "2026-01-01", "old": 1, "new": 2,
            "pct": 100, "unit": "EA", "cause": "labeler_price_action", "peers": 0, "sisters": 0, "peer_labelers": [],
            "history": [["2026-01-01", 2]]}
    monkeypatch.setattr(site, "signals", lambda db: [evil])
    site.build(DEFAULT_FIXTURE, str(tmp_path))
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "</script><script>alert" not in page and _data(page)["signals"][0]["name"] == evil["name"]


def test_lookup_covers_every_package_once(tmp_path):
    db = DuckDbGold(DEFAULT_FIXTURE)
    out = site.lookup(db)
    assert len(out["rows"]) == site.headline(db)["packages"] == len({r[0] for r in out["rows"]})
    assert all(0 <= r[2] < len(out["labelers"]) for r in out["rows"])


def test_governance_numbers_on_the_page_are_measured_not_typed(tmp_path):
    data = site.build(DEFAULT_FIXTURE, str(tmp_path))["gov"]
    first, _second, miss = data["examples"]
    assert "Lopez" in first[0] and "opez" not in first[1] and miss[0] == miss[1]
    assert data["privacy"]["removed"] < data["privacy"]["details"], "the page says misses exist"
    for name in ("collect", "clean", "remember", "ask", "hunt", "decide"):
        assert list((tmp_path / "assets").glob(f"step-?-{name}.webp"))
