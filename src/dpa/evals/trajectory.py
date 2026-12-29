"""Score the path the agent took, not only the answer it reached.

A right answer can hide a bad path: the same call made twice, a failed call it never recovered from,
or five steps where one would do. Those cost money and break first when the data or the model changes.
Everything here is code over the recorded steps, so it runs free on every push, like the rest of the gate.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

STEP_BUDGET = 3  # tool calls allowed by default; a golden item can override with expect.max_tool_calls


@dataclass
class Trajectory:
    tool_calls: int
    repeated_calls: int   # same tool with the same arguments, again
    failed_calls: int
    recovered: bool | None  # after a failed call, was the answer still right? None if nothing failed
    over_budget: bool
    clean: bool           # right tool, nothing repeated, nothing failed, within budget


def _key(step: dict) -> tuple[str, str]:
    try:
        args = json.dumps(json.loads(step.get("arguments") or "{}"), sort_keys=True)
    except (TypeError, ValueError):
        args = str(step.get("arguments"))
    return step["name"], args


def score_trajectory(row: dict, max_tool_calls: int = STEP_BUDGET) -> Trajectory:
    tools = [s for s in row["steps"] if s["kind"] == "tool"]
    repeated = len(tools) - len({_key(s) for s in tools})
    failed = sum(not s["ok"] for s in tools)
    over = len(tools) > max_tool_calls
    right_tool = row["score"].get("tool_ok") is not False
    return Trajectory(
        tool_calls=len(tools), repeated_calls=repeated, failed_calls=failed,
        recovered=bool(row["score"]["correct"]) if failed else None, over_budget=over,
        clean=right_tool and not repeated and not failed and not over)


def summarize_trajectories(rows: list[dict], budgets: dict[str, int] | None = None) -> dict:
    """Only questions that reached the tools count: a refusal has no path to judge."""
    budgets = budgets or {}
    used = {r["id"]: score_trajectory(r, budgets.get(r["id"], STEP_BUDGET))
            for r in rows if any(s["kind"] == "tool" for s in r["steps"])}
    n, failed = len(used), [t for t in used.values() if t.failed_calls]
    return {
        "n": n,
        "clean_path_rate": round(sum(t.clean for t in used.values()) / n, 4) if n else None,
        "avg_tool_calls": round(sum(t.tool_calls for t in used.values()) / n, 2) if n else None,
        "repeated_calls": sum(t.repeated_calls for t in used.values()),
        "failed_calls": sum(t.failed_calls for t in used.values()),
        "recovery_rate": round(sum(bool(t.recovered) for t in failed) / len(failed), 4) if failed else None,
        "not_clean": {qid: {k: v for k, v in asdict(t).items() if k != "clean"}
                      for qid, t in used.items() if not t.clean},
    }
