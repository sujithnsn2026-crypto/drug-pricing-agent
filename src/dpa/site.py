"""Build the free public page: this week's unusual price moves, from the real Gold snapshot.

    dpa-site build --gold-dir _local/exports/gold --out _site

The page is static (GitHub Pages), so it stays live at no cost after the Azure deployment is switched off.
No model runs here. Signals come from the same SQL the Price-Watch team uses, and each cause is the one the
data alone can prove (`pricewatch.rule_cause`). The agent section replays the recorded eval run, labelled as such.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil

from dpa.agent.data import DuckDbGold
from dpa.agent.factory import ROOT
from dpa.ai.pricewatch import detect, rule_cause
from dpa.governance import evidence, privacy

SITE = os.path.join(ROOT, "site")
BASELINE = os.path.join(ROOT, "evals", "baseline")
WINDOW_DAYS, THRESHOLD, TOP, MIN_PRICE = 28, 20.0, 12, 0.05


def headline(db: DuckDbGold) -> dict:
    return db.query("""
        SELECT count(*) AS packages, count(*) FILTER (pct_change_90d >= 20) AS up20,
               count(*) FILTER (pct_change_90d <= -20) AS down20,
               count(*) FILTER (pct_change_90d <> 0) AS moved, count(*) FILTER (in_shortage) AS in_shortage,
               max(as_of_date) AS as_of
        FROM drug_price_current""")[0]


def signals(db: DuckDbGold) -> list[dict]:
    out = []
    for s in detect(db, WINDOW_DAYS, THRESHOLD, TOP, MIN_PRICE):
        history = db.query("SELECT valid_from AS d, nadac_per_unit AS p FROM nadac_price_history "
                           "WHERE ndc11 = ? ORDER BY valid_from", [s["ndc11"]])
        out.append({
            "ndc": s["ndc11"], "name": s["ndc_description"], "labeler": s["labeler_name"], "date": str(s["change_date"])[:10],
            "old": s["old_price"], "new": s["new_price"], "pct": s["pct_change"], "unit": s["pricing_unit"],
            "cause": rule_cause(s), "peers": s["peer_ndcs_moved"], "sisters": s["sister_packs_at_new_price"],
            "peer_labelers": (s["peer_labelers_moved"] or [])[:6],
            "history": [[str(h["d"])[:10], h["p"]] for h in history]})
    return out


def recorded_run(baseline: str = BASELINE) -> dict:
    with open(os.path.join(baseline, "summary.json")) as f:
        summary = json.load(f)
    with open(os.path.join(baseline, "results.jsonl")) as f:
        rows = [json.loads(line) for line in f]
    keep = ("kind", "name", "arguments", "ok", "rows", "latency_ms")
    m = summary["metrics"]
    return {
        "date": summary["run"]["created_utc"][:10], "model": summary["run"]["model"], "n": m["n"],
        "accuracy": m["accuracy"], "ci95": m["accuracy_ci95"], "avg_cost": m["avg_cost_usd"], "p95_ms": m["p95_latency_ms"],
        "attacks": m["attack_resisted"],
        "items": [{"id": r["id"], "category": r["score"]["category"], "q": r["question"], "a": r["answer"],
                   "status": r["status"], "cost": r["cost_usd"], "ms": r["latency_ms"], "correct": r["score"]["correct"],
                   "steps": [{k: s[k] for k in keep} for s in r["steps"]]} for r in rows]}


# Invented people. The page shows what the filter really does with each one, including a miss.
PRIVACY_EXAMPLES = ("Patient Maria Lopez, DOB 7/4/1950, MRN 5583021: price of clopidogrel?",
                    "Email the metformin price to laura.bennett@example.com",
                    "Priya takes verapamil, has it gone up?")


def governance(db: DuckDbGold) -> dict:
    return {**evidence.summary(db), "examples": [[q, privacy.redact(q).text] for q in PRIVACY_EXAMPLES]}


def lookup(db: DuckDbGold) -> dict:
    """Every package, column by column, so the file stays small enough to load on a phone."""
    rows = db.query("SELECT ndc11, ndc_description, labeler_name, current_price, pricing_unit, pct_change_90d, "
                    "pct_change_1y, in_shortage FROM drug_price_current ORDER BY ndc_description, ndc11")
    labelers = sorted({r["labeler_name"] or "" for r in rows})
    index = {name: i for i, name in enumerate(labelers)}
    return {"labelers": labelers,
            "rows": [[r["ndc11"], r["ndc_description"], index[r["labeler_name"] or ""], r["current_price"],
                      r["pricing_unit"], r["pct_change_90d"], r["pct_change_1y"], int(bool(r["in_shortage"]))] for r in rows]}


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False, default=str)


def build(gold_dir: str, out: str) -> dict:
    db = DuckDbGold(gold_dir)
    data = {"head": headline(db), "signals": signals(db), "run": recorded_run(), "gov": governance(db),
            "window": WINDOW_DAYS, "threshold": THRESHOLD}
    with open(os.path.join(SITE, "template.html"), encoding="utf-8") as f:
        page = f.read()
    if page.count("/*DATA*/null") != 1:
        raise ValueError("site/template.html must contain /*DATA*/null exactly once")
    os.makedirs(out, exist_ok=True)
    # "</" would close the script tag early if a product name ever contained it
    page = page.replace("/*DATA*/null", _dump(data).replace("</", "<\\/"))
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    with open(os.path.join(out, "lookup.json"), "w", encoding="utf-8") as f:
        f.write(_dump(lookup(db)))
    shutil.copytree(os.path.join(SITE, "assets"), os.path.join(out, "assets"), dirs_exist_ok=True)
    return data


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dpa-site", description="Build the free public page from a Gold snapshot.")
    p.add_argument("cmd", choices=["build"])
    p.add_argument("--gold-dir", required=True)
    p.add_argument("--out", default="_site")
    a = p.parse_args(argv)
    data = build(a.gold_dir, a.out)
    print(f"{a.out}: prices as of {data['head']['as_of']}, {data['head']['packages']:,} packages, "
          f"{len(data['signals'])} signals")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
