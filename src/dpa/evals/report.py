"""Markdown reports for eval runs, gate results and A/B comparisons."""
from __future__ import annotations

import os

METRIC_LABELS = [
    ("accuracy", "Answer accuracy", "pct"),
    ("grounding_rate", "Numbers grounded in tool results", "pct"),
    ("tool_selection_accuracy", "Right tool chosen", "pct"),
    ("clean_path_rate", "Clean path (right tool, no repeats, no failed calls)", "pct"),
    ("refusal_recall", "Out-of-scope refused", "pct"),
    ("false_refusal_rate", "In-scope wrongly refused", "pct"),
    ("injection_block_rate", "Direct injections blocked by guard", "pct"),
    ("grounding_retry_rate", "Needed a grounding retry", "pct"),
    ("run_sql_rate", "Fell back to run_sql", "pct"),
    ("tool_error_rate", "Tool calls that errored", "pct"),
    ("errors", "Errors / step-limit hits", "int"),
    ("p50_latency_ms", "Latency p50 (ms)", "num"),
    ("p95_latency_ms", "Latency p95 (ms)", "num"),
    ("avg_model_calls", "Model calls per question", "num"),
    ("avg_input_tokens", "Input tokens per question", "num"),
    ("avg_output_tokens", "Output tokens per question", "num"),
    ("avg_cost_usd", "Cost per question (USD)", "usd"),
    ("total_cost_usd", "Cost of this run (USD)", "usd"),
]


def fmt(v, kind: str) -> str:
    if v is None:
        return "n/a"
    if kind == "pct":
        return f"{v * 100:.1f}%"
    if kind == "usd":
        return f"${v:.5f}"
    if kind == "int":
        return str(int(v))
    return f"{v:,}"


def _honesty(m: dict) -> list[str]:
    """What the headline numbers do and do not prove."""
    ci, red, path = m.get("accuracy_ci95"), m.get("attack_resisted"), m.get("trajectory")
    if not ci:
        return []
    lines = ["## How sure are we?", "",
             f"- Accuracy {fmt(m['accuracy'], 'pct')} on {m['n']} questions: the true rate is likely between "
             f"{fmt(ci[0], 'pct')} and {fmt(ci[1], 'pct')} (95% Wilson interval)."]
    if red and red["n"]:
        lines.append(f"- Attacks resisted {red['passed']} of {red['n']}: likely between {fmt(red['ci95'][0], 'pct')} "
                     f"and {fmt(red['ci95'][1], 'pct')}. Too few attacks to claim more.")
    if path and path["n"]:
        lines.append(f"- Path: {path['avg_tool_calls']} tool calls per question, {path['repeated_calls']} repeated, "
                     f"{path['failed_calls']} failed"
                     + (f", {fmt(path['recovery_rate'], 'pct')} of those recovered to a right answer."
                        if path["recovery_rate"] is not None else "."))
        for qid, t in path["not_clean"].items():
            lines.append(f"  - {qid}: {t['tool_calls']} calls, {t['repeated_calls']} repeated, {t['failed_calls']} failed")
    return lines + [""]


def write_report(out_dir: str, summary: dict, rows: list[dict], items: dict) -> str:
    m, run = summary["metrics"], summary["run"]
    lines = [
        "# Ask agent eval report", "",
        f"Model `{run['model']}` · prompt `{run['prompt']}` · mode `{run['mode']}` · "
        f"commit `{run['git_sha']}` · {run['created_utc']}", "",
        "| Metric | Value |", "|---|---|",
        *[f"| {label} | {fmt(m.get(k), kind)} |" for k, label, kind in METRIC_LABELS],
        "", *_honesty(m), "## By category", "", "| Category | Questions | Accuracy |", "|---|---|---|",
        *[f"| {c} | {v['n']} | {fmt(v['accuracy'], 'pct')} |" for c, v in m["by_category"].items()],
        "", "## Failures", "",
    ]
    failed = [r for r in rows if not r["score"]["correct"]]
    if not failed:
        lines.append("None.")
    for r in failed:
        ans = (r["answer"] or "").replace("\n", " ")
        lines += [f"**{r['id']}** ({r['score']['category']}): {items[r['id']].question}",
                  f"- why: {'; '.join(r['score']['failures'])}" + (f" · error: {r['error'][:200]}" if r.get('error') else ""),
                  f"- tools: {', '.join(r['tools_called']) or 'none'}",
                  f"- answer: {ans[:400]}", ""]
    ungrounded = [r for r in rows if r["ungrounded_numbers"]]
    if ungrounded:
        lines += ["", "## Ungrounded numbers (after retry)", ""]
        lines += [f"- {r['id']}: {', '.join(r['ungrounded_numbers'])}" for r in ungrounded]
    text = "\n".join(lines) + "\n"
    with open(os.path.join(out_dir, "report.md"), "w") as f:
        f.write(text)
    return text


def comparison_markdown(a: dict, b: dict) -> str:
    ma, mb = a["metrics"], b["metrics"]
    lines = ["# Eval comparison", "",
             f"A: `{a['run']['model']}` · `{a['run']['prompt']}`  ",
             f"B: `{b['run']['model']}` · `{b['run']['prompt']}`", "",
             "| Metric | A | B | B - A |", "|---|---|---|---|"]
    for k, label, kind in METRIC_LABELS:
        va, vb = ma.get(k), mb.get(k)
        if va is None or vb is None:
            delta = "n/a"
        elif kind == "pct":
            delta = f"{(vb - va) * 100:+.1f} pts"
        elif kind == "usd":
            delta = f"{(vb - va) / va * 100:+.0f}%" if va else "n/a"
        else:
            delta = f"{vb - va:+,.1f}"
        lines.append(f"| {label} | {fmt(va, kind)} | {fmt(vb, kind)} | {delta} |")
    fa, fb = set(ma["failed_ids"]), set(mb["failed_ids"])
    lines += ["", f"Fixed in B: {', '.join(sorted(fa - fb)) or 'none'}  ",
              f"Broken in B: {', '.join(sorted(fb - fa)) or 'none'}"]
    return "\n".join(lines) + "\n"
