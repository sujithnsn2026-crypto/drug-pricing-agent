"""Trajectory scoring, confidence ranges, and re-scoring saved runs. No model calls."""
import json
import shutil

import pytest

from dpa.evals.gate import BASELINE_DIR
from dpa.evals.runner import rescore
from dpa.evals.stats import wilson_interval
from dpa.evals.trajectory import score_trajectory, summarize_trajectories


def _row(qid, calls, correct=True, tool_ok=True):
    steps = [{"kind": "model", "name": "m", "arguments": "", "ok": True}]
    steps += [{"kind": "tool", "name": n, "arguments": a, "ok": ok} for n, a, ok in calls]
    return {"id": qid, "steps": steps, "score": {"correct": correct, "tool_ok": tool_ok}}


def test_same_call_twice_is_repeated_even_if_the_json_is_written_differently():
    t = score_trajectory(_row("a", [("price_history", '{"ndc11":"1","n":2}', True),
                                    ("price_history", '{"n": 2, "ndc11": "1"}', True)]))
    assert t.repeated_calls == 1 and not t.clean


def test_same_tool_with_new_arguments_is_not_a_repeat():
    t = score_trajectory(_row("a", [("get_drug_price", '{"ndc11":"1"}', True), ("get_drug_price", '{"ndc11":"2"}', True)]))
    assert t.repeated_calls == 0 and t.clean


def test_failed_call_counts_as_recovered_only_when_the_answer_is_right():
    good = score_trajectory(_row("a", [("run_sql", "{}", False), ("search_drugs", "{}", True)]))
    bad = score_trajectory(_row("b", [("run_sql", "not json", False)], correct=False))
    assert good.recovered is True and bad.recovered is False
    assert not good.clean and not bad.clean


def test_budget_and_wrong_tool_make_a_path_unclean():
    many = [("get_drug_price", f'{{"ndc11":"{i}"}}', True) for i in range(4)]
    assert score_trajectory(_row("a", many)).over_budget
    assert not score_trajectory(_row("a", many), max_tool_calls=4).over_budget
    assert not score_trajectory(_row("a", many[:1], tool_ok=False)).clean


def test_questions_without_tools_are_left_out():
    s = summarize_trajectories([_row("refused", []), _row("a", [("run_sql", "{}", True)])])
    assert s["n"] == 1 and s["clean_path_rate"] == 1.0 and s["recovery_rate"] is None


@pytest.mark.parametrize("k,n,lo,hi", [(39, 39, 0.910, 1.0), (6, 6, 0.610, 1.0), (0, 10, 0.0, 0.278), (50, 100, 0.404, 0.596)])
def test_wilson_interval_matches_published_values(k, n, lo, hi):
    assert wilson_interval(k, n) == pytest.approx((lo, hi), abs=0.001)


def test_wilson_interval_edges():
    assert wilson_interval(0, 0) is None
    with pytest.raises(ValueError):
        wilson_interval(3, 2)


def test_rescore_keeps_the_recorded_answers_and_matches_the_committed_baseline(tmp_path):
    run = tmp_path / "baseline"
    shutil.copytree(BASELINE_DIR, run)
    before = (run / "results.jsonl").read_text()
    summary = rescore(str(run))
    assert (run / "results.jsonl").read_text() == before
    committed = json.load(open(f"{BASELINE_DIR}/summary.json"))
    assert json.loads(json.dumps(summary)) == committed
