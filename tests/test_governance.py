"""Governance that the code enforces: policy, off switch, privacy, audit log, evidence."""
import datetime as dt
import json

import pytest
import yaml
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from dpa.agent.agent import AskAgent
from dpa.agent.data import DuckDbGold
from dpa.agent.factory import make_agent
from dpa.agent.llm import AzureOpenAIClient, LLMResponse, ScriptedClient, ToolCall, Usage
from dpa.agent.tools import Tool, build_tools
from dpa.governance import evidence, privacy
from dpa.governance.audit import AuditLog, verify
from dpa.governance.policy import KILL_SWITCH_ENV, PolicyViolation, load_policy, parse_policy
from dpa.llmops.prompts import load_prompt

MODEL = "gpt-4.1-mini"
SECRET = "Patient Maria Lopez, MRN 5583021, phone 312-555-0147: price of clopidogrel?"
VALUES = ("Maria", "opez", "5583021", "312-555-0147")


@pytest.fixture(scope="module")
def db():
    return DuckDbGold()


def tool_turn():
    return LLMResponse(None, [ToolCall("c1", "search_drugs", '{"query": "amoxicillin"}')], Usage(10, 1), finish_reason="tool_calls")


def final(text="Done."):
    return LLMResponse(text, [], Usage(10, 1), finish_reason="stop")


# ---- policy
def test_agent_refuses_to_start_outside_the_policy(db):
    policy, prompt, llm = load_policy(), load_prompt("ask_agent"), ScriptedClient(lambda m: final())
    tools = build_tools(db)
    with pytest.raises(PolicyViolation, match="not approved"):
        AskAgent(llm, tools, prompt, "some-unapproved-model", policy=policy)
    extra = {**tools, "update_price": Tool("update_price", "", {}, lambda: [])}
    with pytest.raises(PolicyViolation, match="update_price"):
        AskAgent(llm, extra, prompt, MODEL, policy=policy)
    with pytest.raises(PolicyViolation, match="steps"):
        AskAgent(llm, tools, prompt, MODEL, policy=policy, max_steps=99)


def test_a_tool_that_writes_cannot_be_approved_by_listing_it():
    with open(evidence.os.path.join(evidence.GOVERNANCE_DIR, "policy.yaml")) as f:
        doc = yaml.safe_load(f)
    doc["tools"]["update_price"] = {"action": "write"}
    doc["systems"]["ask-agent"]["tools"].append("update_price")
    with pytest.raises(PolicyViolation, match="only read tools"):
        parse_policy(doc).check_tools("ask-agent", ["update_price"])


def test_policy_must_state_purpose_and_limits():
    with pytest.raises(PolicyViolation, match="missing"):
        parse_policy({"version": "1"})


def test_live_client_checks_the_policy_before_any_call(monkeypatch):
    client = AzureOpenAIClient.__new__(AzureOpenAIClient)  # no network client exists, so reaching it would crash
    with pytest.raises(PolicyViolation, match="not an approved model"):
        client.complete([], None, "some-unapproved-model")
    monkeypatch.setenv(KILL_SWITCH_ENV, "on")
    with pytest.raises(PolicyViolation, match="off switch"):
        client.complete([], None, MODEL)


def test_off_switch_stops_a_run_that_has_already_started(db, monkeypatch, tmp_path):
    calls, stop = [], tmp_path / "STOP"
    monkeypatch.setenv("DPA_KILL_SWITCH_FILE", str(stop))

    def script(_messages):
        calls.append(1)
        stop.touch()  # someone pulls the switch while the model is working
        return tool_turn()

    r = make_agent(model=MODEL, db=db, llm=ScriptedClient(script)).ask("price of amoxicillin")
    assert r.status == "switched_off" and len(calls) == 1
    assert make_agent(model=MODEL, db=db, llm=ScriptedClient(script)).ask("price of amoxicillin").model_calls == 0
    assert len(calls) == 1


# ---- privacy
def test_personal_details_never_reach_the_model_trace_or_log(db, monkeypatch, tmp_path):
    monkeypatch.setenv("DPA_TRACE_CONTENT", "true")  # the worst case: content tracing is on
    exporter, provider = InMemorySpanExporter(), TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    seen = []

    def script(messages):
        seen.append(json.dumps(messages))
        return final("I found no price for that.")

    log = tmp_path / "audit.jsonl"
    agent = AskAgent(ScriptedClient(script), build_tools(db), load_prompt("ask_agent"), MODEL, tracer=provider.get_tracer("t"),
                     policy=load_policy(), audit=AuditLog(str(log)))
    r = agent.ask(SECRET)
    everything = " ".join([*seen, json.dumps(r.to_dict(), default=str), log.read_text(),
                           *(json.dumps(dict(s.attributes), default=str) for s in exporter.get_finished_spans())])
    assert seen and "clopidogrel" in seen[0]
    assert not [v for v in VALUES if v in everything]
    assert r.redacted == {"NAME": 1, "RECORD_NUMBER": 1, "PHONE": 1} and r.notice


def test_privacy_filter_meets_the_policy_and_leaves_real_questions_alone(db):
    m = evidence.measure_privacy()
    assert m["recall"] >= load_policy().privacy["min_recall"] and not m["wrongly_changed"]
    with open(evidence.os.path.join(evidence.ROOT, "evals", "golden.yaml")) as f:
        questions = [i["question"] for i in yaml.safe_load(f)["items"]]
    for r in db.query("SELECT DISTINCT ndc_description AS n, labeler_name AS l, ndc11 AS c FROM drug_price_current"):
        questions += [f"What does {r['n']} cost?", f"Patient price of {r['n'].title()}",
                      f"Compare {(r['l'] or '').title()} and others", f"price of NDC {r['c']}"]
    assert not [q for q in questions if privacy.redact(q).any]


def test_no_piece_of_a_name_is_left_behind():
    for name in ("Maria Lopez", "John Q. Smith", "John Q Smith", "Sunita Rao", "Ann-Marie O'Neil"):
        assert privacy.redact(f"Patient {name} needs insulin").text == "Patient [NAME REMOVED] needs insulin"


def test_card_numbers_need_a_valid_check_digit():
    assert privacy.redact("card 4111 1111 1111 1111").removed == {"CARD": 1}
    assert not privacy.redact("code 4111 1111 1111 1112").any


# ---- audit log
@pytest.mark.parametrize("damage", ["edit", "delete", "reorder"])
@pytest.mark.parametrize("key", [None, "k"])
def test_audit_log_shows_any_change(tmp_path, monkeypatch, damage, key):
    if key:
        monkeypatch.setenv("DPA_AUDIT_KEY", key)
    path = tmp_path / "a.jsonl"
    log = AuditLog(str(path))
    for i in range(4):
        head = log.append("answer", n=i)["hash"]
    assert verify(str(path), head)[0]
    lines = path.read_text().splitlines()
    if damage == "edit":
        lines[1] = lines[1].replace('"n":1', '"n":9')
    elif damage == "delete":
        del lines[1]
    else:
        lines[1], lines[2] = lines[2], lines[1]
    path.write_text("\n".join(lines) + "\n")
    assert not verify(str(path))[0]


def test_lines_cut_from_the_end_need_the_saved_last_hash(tmp_path):
    path = tmp_path / "a.jsonl"
    log = AuditLog(str(path))
    head = [log.append("answer", n=i)["hash"] for i in range(3)][-1]
    path.write_text("\n".join(path.read_text().splitlines()[:2]) + "\n")
    assert verify(str(path))[0]  # the chain alone cannot see this, which is why the head is kept elsewhere
    assert not verify(str(path), head)[0]


def test_audit_log_refuses_content(tmp_path):
    with pytest.raises(ValueError, match="never stores content"):
        AuditLog(str(tmp_path / "a.jsonl")).append("answer", question="hello")


def test_no_record_no_answer(db):
    class Broken:
        def append(self, *_a, **_k):
            raise OSError("disk full")

    agent = AskAgent(ScriptedClient(lambda m: final("A real answer")), build_tools(db), load_prompt("ask_agent"), MODEL, audit=Broken())
    r = agent.ask("price of amoxicillin")
    assert r.status == "error" and "A real answer" not in r.answer


# ---- people
def test_rejection_needs_a_reason_and_is_logged(tmp_path, monkeypatch):
    from dpa.ai import pricewatch

    finding = pricewatch.Finding(id=1, signal={"ndc11": "1", "ndc_description": "X", "pct_change": 50}, report={"likely_cause": "unknown"},
                                 verified=True)
    pricewatch._save(str(tmp_path), {"signals": 1}, [finding])
    log = tmp_path / "audit.jsonl"
    monkeypatch.setenv("DPA_AUDIT_PATH", str(log))
    with pytest.raises(ValueError, match="Say why"):
        pricewatch.review(str(tmp_path), approve=[], reject=[1])
    with pytest.raises(ValueError, match="both"):
        pricewatch.review(str(tmp_path), approve=[1], reject=[1], note="?")
    assert not log.exists()
    pricewatch.review(str(tmp_path), approve=[], reject=[1], note="It caught up with its sister packs", reviewer="SN")
    rec = json.loads(log.read_text())
    assert rec["decision"] == "rejected" and rec["reviewer"] == "SN" and rec["reason_given"] and "sister" not in log.read_text()


def test_chat_page_says_it_is_an_ai_and_shows_what_was_removed(db, monkeypatch):
    from fastapi.testclient import TestClient

    from dpa.ai import web

    agent = make_agent(model=MODEL, db=db, llm=ScriptedClient(lambda m: final("No price found.")))
    monkeypatch.setattr(web, "_agent", lambda: agent)
    c = TestClient(web.app)
    assert "You are talking to an AI" in c.get("/").text
    r = c.post("/api/ask", json={"question": SECRET}).json()
    assert r["notice"] and not [v for v in VALUES if v in json.dumps(r)]
    health = c.get("/healthz").json()
    assert health["ai_enabled"] and health["policy_version"] == load_policy().version


# ---- evidence
def test_every_control_has_code_a_test_and_every_owasp_risk_an_answer():
    assert evidence.check_controls() == []


def test_every_column_is_catalogued_and_a_new_one_fails(db):
    assert evidence.check_data(db) == []

    class WithPatients:
        def query(self, sql):
            return [*db.query(sql), {"table_name": "drug_price_current", "column_name": "patient_name"}]

    assert evidence.check_data(WithPatients()) == ["drug_price_current.patient_name is not in governance/data.yaml"]


def test_attacks_meet_their_expected_result(db):
    results = evidence.measure_attacks(db)
    assert not [a["id"] for a in results if a["caught"] != a["expected"]]
    assert all(a.get("caught_by") for a in results if not a["expected"]), "a known miss must say what stops it instead"


def test_overdue_review_and_retired_model_are_reported():
    assert evidence.check_dates(dt.date(2026, 12, 28)) == ([], [])
    assert "retires in" in evidence.check_dates(dt.date(2027, 2, 1))[1][0]
    late = evidence.check_dates(dt.date(2027, 5, 1))[0]
    assert len(late) == 2


def test_the_published_report_is_current(db):
    with open(evidence.REPORT, encoding="utf-8") as f:
        assert f.read() == evidence.report(db), "run `dpa-govern report`"
