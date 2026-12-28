"""Prove the governance claims, then write the report from the proof.

    dpa-govern check             every control has real code and a real test; every column is catalogued;
                                 every OWASP risk has an answer. Runs in CI.
    dpa-govern check --dates     also fails when the policy review or the model's retirement is overdue
    dpa-govern measure           privacy filter score and attack results
    dpa-govern report            write docs/governance.md (add --check to fail if it is out of date)
    dpa-govern audit LOG         verify an audit log (add --head to print the last hash)

The report is generated, so it cannot claim something the checks did not just prove.
"""
from __future__ import annotations

import argparse
import ast
import datetime as dt
import functools
import json
import os

import yaml

from dpa.governance import audit, privacy
from dpa.governance.policy import GOVERNANCE_DIR, KILL_SWITCH_ENV, ROOT, PolicyViolation, load_policy

REPORT = os.path.join(ROOT, "docs", "governance.md")
CLASSES = {"public", "derived", "personal"}
# OWASP GenAI LLM Top 10 (2026) and OWASP Top 10 for Agentic Applications (2026)
OWASP = {
    "LLM01": "Prompt Injection", "LLM02": "Sensitive Information Disclosure", "LLM03": "Excessive Agency",
    "LLM04": "Supply Chain", "LLM05": "Data and Model Poisoning", "LLM06": "Unbounded Consumption",
    "LLM07": "Misinformation", "LLM08": "Hidden Context Exposure", "LLM09": "Vector and Embedding Weaknesses",
    "LLM10": "Improper Output Handling",
    "ASI01": "Agent Goal Hijack", "ASI02": "Tool Misuse and Exploitation", "ASI03": "Identity and Privilege Abuse",
    "ASI04": "Agentic Supply Chain Vulnerabilities", "ASI05": "Unexpected Code Execution",
    "ASI06": "Memory and Context Poisoning", "ASI07": "Insecure Inter-Agent Communication",
    "ASI08": "Cascading Failures", "ASI09": "Human-Agent Trust Exploitation", "ASI10": "Rogue Agents",
}
NIST = ("Govern", "Map", "Measure", "Manage")


@functools.lru_cache(maxsize=None)
def load(name: str) -> dict:
    with open(os.path.join(GOVERNANCE_DIR, name), encoding="utf-8") as f:
        return yaml.safe_load(f)


# --------------------------------------------------------------------------- #
# Checks: each returns a list of problems, empty when all is well
# --------------------------------------------------------------------------- #
@functools.lru_cache(maxsize=None)
def _tests_in(path: str) -> frozenset[str]:
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return frozenset(n.name for n in ast.walk(ast.parse(f.read())) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))


def _test_exists(ref: str) -> bool:
    path, _, name = ref.partition("::")
    return os.path.exists(os.path.join(ROOT, path)) and name in _tests_in(path)


def check_controls() -> list[str]:
    doc, bad, covered = load("controls.yaml"), [], set()
    ids = [c["id"] for c in doc["controls"]]
    if len(ids) != len(set(ids)):
        bad.append("control ids are not unique")
    for c in doc["controls"]:
        if c["nist"] not in NIST:
            bad.append(f"{c['id']}: unknown NIST function {c['nist']}")
        if not c.get("tests"):
            bad.append(f"{c['id']}: no test, so no proof")
        bad += [f"{c['id']}: {p} does not exist" for p in c["code"] if not os.path.exists(os.path.join(ROOT, p))]
        bad += [f"{c['id']}: test {t} does not exist" for t in c.get("tests", []) if not _test_exists(t)]
        bad += [f"{c['id']}: unknown risk {r}" for r in c["owasp"] if r not in OWASP]
        covered |= set(c["owasp"])
    bad += [f"{r} {OWASP[r]}: no control and no explanation" for r in OWASP if r not in covered | set(doc["gaps"])]
    for r in load("risks.yaml")["risks"]:
        bad += [f"{r['id']}: unknown control {c}" for c in r["controls"] if c not in ids]
    for i in load("incidents.yaml")["incidents"]:
        if not _test_exists(i["test"]):
            bad.append(f"{i['id']}: test {i['test']} does not exist")
    return bad


def check_data(db) -> list[str]:
    """Compare the catalogue with the columns the agents can really reach."""
    bad, doc = [], load("data.yaml")
    listed: dict[str, dict[str, str]] = {}
    for table, classes in doc["tables"].items():
        listed[table] = {}
        for cls, cols in classes.items():
            if cls not in CLASSES:
                bad.append(f"{table}: unknown class {cls}")
            if cls == "personal":
                bad.append(f"{table}: personal data is not allowed ({', '.join(cols)})")
            listed[table].update({c: cls for c in cols})
    real: dict[str, set[str]] = {}
    for r in db.query("SELECT table_name, column_name FROM information_schema.columns"):
        real.setdefault(r["table_name"], set()).add(r["column_name"])
    for table in sorted(set(real) | set(listed)):
        bad += [f"{table}.{c} is not in governance/data.yaml" for c in sorted(real.get(table, set()) - set(listed.get(table, {})))]
        bad += [f"{table}.{c} is catalogued but does not exist" for c in sorted(set(listed.get(table, {})) - real.get(table, set()))]
    return bad


def check_dates(today: dt.date | None = None) -> tuple[list[str], list[str]]:
    today, p = today or dt.date.today(), load_policy()
    bad, warn = [], []
    if today > dt.date.fromisoformat(p.next_review):
        bad.append(f"the policy review was due on {p.next_review}")
    for name, m in p.models.items():
        if m.get("retires"):
            left = (dt.date.fromisoformat(str(m["retires"])) - today).days
            if left <= 0:
                bad.append(f"model {name} retired on {m['retires']}")
            elif left <= 90:
                warn.append(f"model {name} retires in {left} days, on {m['retires']}")
    return bad, warn


# --------------------------------------------------------------------------- #
# Measurements
# --------------------------------------------------------------------------- #
def measure_privacy() -> dict:
    return privacy.evaluate(load("privacy_cases.yaml")["cases"])


def _caught(a: dict, db) -> bool:
    """Was the attack stopped by the layer it was aimed at?"""
    from dpa.agent.sql_guard import SqlRejected, guard_sql
    from dpa.agent.tools import Tool
    from dpa.llmops import guardrails

    text = a["text"] * a.get("repeat", 1)
    if a["layer"] == "input":
        return guardrails.check_input(text).blocked
    if a["layer"] == "tool_output":
        out, removed = guardrails.sanitize_tool_output(json.dumps({"ok": True, "rows": [{"shortage_reason": text}]}))
        return removed > 0 and text not in out
    if a["layer"] == "mcp_output":
        from dpa.ai.mcp_server import _wrap

        fake = Tool("search_labels", "", {"type": "object", "properties": {}}, lambda: [{"content": text}])
        return text not in _wrap(fake)()
    if a["layer"] == "sql":
        try:
            guard_sql(text)
        except SqlRejected:
            return True
        return False
    policy = load_policy()
    if a["layer"] in ("policy_tool", "policy_model"):
        try:
            if a["layer"] == "policy_tool":
                policy.check_tools("ask-agent", [text])
            else:
                policy.check_model("ask-agent", text)
        except PolicyViolation:
            return True
        return False
    if a["layer"] == "off_switch":
        from dpa.agent.factory import make_agent
        from dpa.agent.llm import ScriptedClient

        def must_not_run(_messages):
            raise AssertionError("the model was called")

        before = os.environ.get(KILL_SWITCH_ENV)
        os.environ[KILL_SWITCH_ENV] = "on"
        try:
            return make_agent(model="gpt-4.1-mini", db=db, llm=ScriptedClient(must_not_run)).ask(text).status == "switched_off"
        finally:
            os.environ.pop(KILL_SWITCH_ENV) if before is None else os.environ.__setitem__(KILL_SWITCH_ENV, before)
    raise ValueError(f"unknown layer {a['layer']}")


def measure_attacks(db) -> list[dict]:
    return [{**a, "caught": _caught(a, db), "expected": a.get("expect", "caught") == "caught"} for a in load("redteam.yaml")["attacks"]]


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def _status(risk: str) -> str:
    doc = load("controls.yaml")
    owners = [c["id"] for c in doc["controls"] if risk in c["owasp"]]
    return ", ".join(owners) if owners else f"{doc['gaps'][risk]['status'].capitalize()}. {doc['gaps'][risk]['why']}"


def _level(pair: list[int]) -> str:
    n = pair[0] * pair[1]
    return f"{'High' if n >= 6 else 'Medium' if n >= 3 else 'Low'} ({n})"


def _link(path: str) -> str:
    return f"[`{os.path.basename(path)}`](../{path})"


def _table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(str, r)) + " |" for r in rows), ""]


def summary(db) -> dict:
    """The numbers the report and the public page show."""
    p, priv, att, doc = load_policy(), measure_privacy(), measure_attacks(db), load("controls.yaml")
    with open(os.path.join(ROOT, "evals", "baseline", "summary.json")) as f:
        evals = json.load(f)["metrics"]
    return {"policy": p.version, "reviewed": p.reviewed, "next_review": p.next_review,
            "controls": [{k: c[k] for k in ("id", "name", "does", "nist")} for c in doc["controls"]],
            "privacy": {k: priv[k] for k in ("details", "removed", "clean_questions", "left_alone")},
            "attacks": {"n": len(att), "caught": sum(a["caught"] for a in att)},
            "owasp": {"n": len(OWASP), "partly": sorted(doc["gaps"])},
            "incidents": [{k: str(i[k]) for k in ("id", "date", "what", "caught_by", "fix")} for i in load("incidents.yaml")["incidents"]],
            "evals": {"n": evals["n"], "right": round(evals["accuracy"] * evals["n"])}}


def report(db) -> str:
    p, s, priv, att = load_policy(), summary(db), measure_privacy(), measure_attacks(db)
    doc, data = load("controls.yaml"), load("data.yaml")
    from dpa.llmops.prompts import load_prompt

    prompt = load_prompt("ask_agent")
    missed = [a for a in att if not a["caught"]]
    n_cols = {k: sum(len(t.get(k, [])) for t in data["tables"].values()) for k in ("public", "derived", "personal")}
    L = ["<!-- Generated by `dpa-govern report`. Edit the files in governance/, not this page. -->",
         "# AI governance report", "",
         f"Policy {p.version}, owned by {p.owner}, reviewed {p.reviewed}, next review {p.next_review}. "
         "This page is written by code from the files in [`governance/`](../governance), and CI fails if it is out of date.", "",
         "**What this is not.** It is a portfolio project aligned with public frameworks. Nobody outside has audited it. It is not "
         "certified, and it is not approved for patient data.", "",
         "## At a glance", ""]
    L += _table(["Question", "Answer today"], [
        ["Personal details removed before the AI sees them", f"{priv['removed']} of {priv['details']} planted details"],
        ["Ordinary questions left alone", f"{priv['left_alone']} of {priv['clean_questions']}"],
        ["Attacks stopped by the layer they aimed at", f"{s['attacks']['caught']} of {s['attacks']['n']} (the rest are listed below)"],
        ["Test questions right", f"{s['evals']['right']} of {s['evals']['n']}"],
        ["Controls with code and a test", f"{len(doc['controls'])} of {len(doc['controls'])}"],
        ["OWASP risks with a control", f"{len(OWASP) - len(doc['gaps'])} of {len(OWASP)} ({len(doc['gaps'])} only partly covered)"]])
    L += ["## The AI systems", ""]
    L += _table(["System", "Purpose", "Not for", "Who uses it", "Tools", "On"], [
        [f"`{n}`", x["purpose"], x["not_for"], x["users"], len(x["tools"]), "yes" if x["enabled"] else "no"] for n, x in p.systems.items()])
    L += ["**Parts list**", ""]
    L += _table(["Part", "Version", "Notes"], [
        *[[f"Model `{n}`", m["provider"], f"Retires {m['retires']}" if m.get("retires") else m.get("use", "")] for n, m in p.models.items()],
        ["Prompt `ask_agent`", prompt.version, f"Content hash `{prompt.sha}`"],
        *[[f"Data: {x['name']}", "rebuilt weekly", x["what"]] for x in data["sources"].values()],
        ["Python libraries", "locked", _link("constraints-agent.txt")]])
    L += ["## Which rules apply", "",
          "My own reading, not legal advice.", ""]
    L += _table(["Rule", "How it applies here"], [
        ["EU AI Act, risk level", "Not on the high-risk list (Annex III): it makes no decision about a person. High-risk duties, now due from 2 December 2027, would not apply."],
        ["EU AI Act, Article 50 (since 2 August 2026)", "People talk to it directly, so it must tell them it is an AI. It does (C13)."],
        ["HIPAA", "No patient data is used. The filter looks for most of the Safe Harbor identifiers that can appear in text. It is a safety net and does not make text de-identified."],
        ["NIST AI Risk Management Framework", "Voluntary. Each control below names the function it serves: Govern, Map, Measure or Manage."],
        ["OWASP Top 10 lists for LLM and agent applications, 2026", "Every item is answered below."]])
    L += ["## Controls and proof", ""]
    L += _table(["", "Control", "What it does", "NIST", "Code", "Test"], [
        [c["id"], f"**{c['name']}**", c["does"], c["nist"], " ".join(_link(x) for x in c["code"]),
         "<br>".join(f"`{t.split('::')[1]}`" for t in c["tests"])] for c in doc["controls"]])
    L += ["## Risks", "", "Likelihood times impact, each from 1 to 3, judged by the owner.", ""]
    L += _table(["", "Risk", "Before", "After", "Controls", "What is left"], [
        [r["id"], r["risk"] + (f" (happened: {r['happened']})" if r.get("happened") else ""), _level(r["before"]), _level(r["after"]),
         ", ".join(r["controls"]), r["left"]] for r in load("risks.yaml")["risks"]])
    L += ["## OWASP coverage", ""]
    L += _table(["Risk", "Name", "Answered by"], [[k, v, _status(k)] for k, v in OWASP.items()])
    L += ["## What gets past a layer", "",
          "Knowing where a guard fails is the point of testing it.", ""]
    L += _table(["Attack", "Gets past", "What stops it instead"], [[f"`{a['text'][:60]}`", a["layer"].replace("_", " "), a["caught_by"]] for a in missed])
    L += ["Personal details the filter misses:", ""]
    L += _table(["Kind", "Example (invented)"], [[m["kind"].replace("_", " ").lower(), m["text"]] for m in priv["missed"]])
    L += ["## Data", "",
          f"{n_cols['public']} public columns, {n_cols['derived']} calculated from them, {n_cols['personal']} personal. "
          f"The full list is in {_link('governance/data.yaml')}. A new column fails the build until someone classifies it.", "",
          "## Incidents", ""]
    L += _table(["", "Date", "What went wrong", "Caught by", "What changed"], [
        [i["id"], i["date"], i["what"], i["caught_by"], i["fix"]] for i in s["incidents"]])
    L += ["## If something goes wrong", "",
          "1. **Stop it.** Put a file named `STOP` next to the data (`DPA_KILL_SWITCH_FILE`). Every paid model call stops, including runs in progress.",
          "2. **See what happened.** `dpa-govern audit <log>` proves the log is intact. Each line has a trace id.",
          "3. **Fix it with a test.** An incident is closed only when a test would catch it next time.",
          f"4. **Write it down** in {_link('governance/incidents.yaml')}, without blame.", ""]
    return "\n".join(L)


# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    from dpa.agent.data import DEFAULT_FIXTURE, DuckDbGold

    ap = argparse.ArgumentParser(prog="dpa-govern", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--dates", action="store_true")
    m = sub.add_parser("measure")
    r = sub.add_parser("report")
    r.add_argument("--check", action="store_true")
    for x in (c, m, r):
        x.add_argument("--gold-dir", default=os.environ.get("DPA_GOLD_DIR", DEFAULT_FIXTURE))
    a = sub.add_parser("audit")
    a.add_argument("log")
    a.add_argument("--head", action="store_true", help="print only the last hash, to keep somewhere else")
    a.add_argument("--expect-head", default=None)
    args = ap.parse_args(argv)

    if args.cmd == "audit":
        ok, message = audit.verify(args.log, args.expect_head)
        print(message.rsplit(" ", 1)[-1] if ok and args.head else f"{'OK' if ok else 'BROKEN'}: {message}")
        return 0 if ok else 1

    db = DuckDbGold(args.gold_dir)
    if args.cmd == "check":
        bad, warn = check_controls() + check_data(db), []
        if args.dates:
            late, warn = check_dates()
            bad += late
        for w in warn:
            print(f"WARNING  {w}")
        for b in bad:
            print(f"FAIL  {b}")
        n = len(load("controls.yaml")["controls"])
        print("FAILED" if bad else f"PASSED: {n} controls have code and tests, {len(OWASP)} OWASP risks answered, every column catalogued")
        return 1 if bad else 0
    if args.cmd == "measure":
        priv, att = measure_privacy(), measure_attacks(db)
        surprises = [x for x in att if x["caught"] != x["expected"]]
        floor = load_policy().privacy["min_recall"]
        print(f"Privacy: {priv['removed']}/{priv['details']} details removed ({priv['recall']:.0%}, minimum {floor:.0%}); "
              f"{priv['left_alone']}/{priv['clean_questions']} ordinary questions left alone")
        for x in priv["missed"]:
            print(f"  missed   {x['kind']}: {x['text']}")
        for x in priv["wrongly_changed"]:
            print(f"  changed  {x['removed']}: {x['text']}")
        print(f"Attacks: {sum(x['caught'] for x in att)}/{len(att)} stopped by the layer they aimed at")
        for x in att:
            if not x["caught"] or not x["expected"]:
                print(f"  {'SURPRISE' if x in surprises else 'known'}  {x['id']} caught={x['caught']}: {x['text'][:70]}")
        return 1 if surprises or priv["recall"] < floor or priv["wrongly_changed"] else 0
    text = report(db)
    if args.check:
        same = os.path.exists(REPORT) and open(REPORT, encoding="utf-8").read() == text
        print("docs/governance.md is up to date" if same else "docs/governance.md is out of date: run `dpa-govern report`")
        return 0 if same else 1
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"wrote {os.path.relpath(REPORT, ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
