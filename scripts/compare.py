"""Aggregate per-run records into a markdown comparison table.

Reads results/stageA-*.json and results/stageC-*.json (and optional B/B2)
written by collect-metrics.py, computes median + range per metric, and
writes results/comparison.md.

Only standard library — no extra deps.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any


METRIC_KEYS: list[tuple[str, str, str]] = [
    # (json path under "turn", label, unit)
    ("totalInputTokens", "Total Prompt Tokens", "tokens"),
    ("maxInputTokens", "Max Prompt Tokens (single request)", "tokens"),
    ("totalOutputTokens", "Total Completion Tokens", "tokens"),
    ("llmRequests", "LLM Requests in Turn", "count"),
    ("toolCalls", "Tool Calls", "count"),
    ("firstTtftMs", "First TTFT", "ms"),
    ("totalDurationMs", "Turn Duration", "ms"),
]


def _load(stage_glob: str, results_dir: Path) -> list[dict[str, Any]]:
    records = []
    for p in sorted(results_dir.glob(stage_glob)):
        try:
            records.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception as exc:  # noqa: BLE001
            print(f"skip {p}: {exc}", file=sys.stderr)
    return records


def _series(records: list[dict[str, Any]], key: str) -> list[float]:
    vals: list[float] = []
    for r in records:
        v = (r.get("turn") or {}).get(key)
        if isinstance(v, (int, float)):
            vals.append(float(v))
    return vals


def _stats(vals: list[float]) -> tuple[str, str, str]:
    if not vals:
        return ("—", "—", "—")
    median = statistics.median(vals)
    return (f"{median:.0f}", f"{min(vals):.0f}", f"{max(vals):.0f}")


def _delta(a_median: str, c_median: str) -> str:
    try:
        a = float(a_median)
        c = float(c_median)
        if a == 0:
            return "n/a"
        return f"{(c - a) / a * 100:+.1f}%"
    except ValueError:
        return "—"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "results",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output markdown path (default: <results-dir>/comparison.md)",
    )
    args = parser.parse_args(argv[1:])
    out = args.out or args.results_dir / "comparison.md"

    a = _load("stageA-*.json", args.results_dir)
    c = _load("stageC-*.json", args.results_dir)

    lines: list[str] = []
    lines.append("# RTK × Copilot — Stage A vs Stage C")
    lines.append("")
    lines.append(f"- Stage A runs: **{len(a)}**")
    lines.append(f"- Stage C runs: **{len(c)}**")
    lines.append("")
    lines.append(
        "| Metric | A median (min–max) | C median (min–max) | Δ (C vs A) |"
    )
    lines.append("|---|---|---|---|")

    for key, label, unit in METRIC_KEYS:
        a_med, a_min, a_max = _stats(_series(a, key))
        c_med, c_min, c_max = _stats(_series(c, key))
        lines.append(
            f"| {label} ({unit}) | {a_med} ({a_min}–{a_max}) | "
            f"{c_med} ({c_min}–{c_max}) | {_delta(a_med, c_med)} |"
        )

    # rtk gain summary (Stage C only)
    rtk_lines: list[str] = []
    for r in c:
        g = r.get("rtkGain")
        if isinstance(g, dict) and "error" not in g:
            rtk_lines.append("```json")
            rtk_lines.append(json.dumps(g, indent=2, ensure_ascii=False))
            rtk_lines.append("```")
            break
    if rtk_lines:
        lines.append("")
        lines.append("## rtk gain (sample, latest Stage C run)")
        lines.extend(rtk_lines)

    lines.append("")
    lines.append("## Per-run breakdown")
    lines.append("")
    for label, records in (("Stage A", a), ("Stage C", c)):
        lines.append(f"### {label}")
        if not records:
            lines.append("_no runs_")
            continue
        lines.append("| collectedAt | input | output | maxInput | ttft (ms) | tool_calls |")
        lines.append("|---|---|---|---|---|---|")
        for r in records:
            t = r.get("turn") or {}
            lines.append(
                "| {ts} | {i} | {o} | {mi} | {tt} | {tc} |".format(
                    ts=r.get("collectedAt", "—"),
                    i=t.get("totalInputTokens", "—"),
                    o=t.get("totalOutputTokens", "—"),
                    mi=t.get("maxInputTokens", "—"),
                    tt=t.get("firstTtftMs", "—"),
                    tc=t.get("toolCalls", "—"),
                )
            )
        lines.append("")

    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
