"""Collect Copilot Chat token / latency metrics for one experiment run.

Parses VS Code Copilot Chat debug logs (JSONL) emitted when
`github.copilot.advanced.debug.overrideLogger` is true, extracts
inputTokens / outputTokens / ttft per `llm_request`, scopes them to one
Copilot turn (or to a time window after a marker), and writes a single
JSON record to results/.

It also captures the current `rtk gain` snapshot (JSON) so Stage C runs
record what RTK itself attributes as savings during the run.

Usage examples
--------------
    # Run **after** a fresh Copilot turn finishes; auto-detect the most
    # recent turn in the most recently-modified debug log.
    python scripts/collect-metrics.py --stage A

    # Restrict to a specific time window (use the timestamp you noted
    # **before** sending the prompt).
    python scripts/collect-metrics.py --stage C --since "2026-05-29T14:32:10"

    # Point at a specific workspace's debug-logs directory (the target
    # project's workspaceStorage, not this rtk_samples one).
    python scripts/collect-metrics.py --stage A --log-dir "C:\\Users\\me\\AppData\\Roaming\\Code\\User\\workspaceStorage\\<id>\\GitHub.copilot-chat\\debug-logs"

Output
------
    results/stage{A|C}-<ISO timestamp>.json

Schema (best-effort, schema-tolerant):
{
  "stage": "A",
  "collectedAt": "...",
  "sourceLog": "...\\main.jsonl",
  "windowStart": "..." | null,
  "turn": {
    "turnId": "0",
    "llmRequests": 3,
    "totalInputTokens": 12345,
    "totalOutputTokens": 678,
    "maxInputTokens": 9000,
    "firstTtftMs": 421,
    "totalDurationMs": 18234,
    "toolCalls": 5,
    "userMessage": "..."  // truncated
  },
  "rtkGain": { ...rtk gain --format json output, or null if rtk absent... }
}
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def _default_log_root() -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return Path.home() / "AppData/Roaming/Code/User/workspaceStorage"
    return Path(appdata) / "Code" / "User" / "workspaceStorage"


def _find_latest_debug_log(log_dir: Path | None) -> Path:
    """Return the most-recently-modified main.jsonl under the search root."""
    if log_dir is not None:
        if log_dir.is_file():
            return log_dir
        candidates = list(log_dir.rglob("main.jsonl"))
    else:
        root = _default_log_root()
        candidates = list(root.rglob("GitHub.copilot-chat/debug-logs/**/main.jsonl"))
    if not candidates:
        raise SystemExit(f"No main.jsonl found under {log_dir or _default_log_root()}")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _collect_session_logs(main_log: Path) -> list[Path]:
    """Return main.jsonl plus all sibling runSubagent-*.jsonl in the same dir."""
    parent = main_log.parent
    siblings = sorted(parent.glob("runSubagent-*.jsonl"))
    return [main_log] + siblings


def _iter_events(path: Path) -> Iterable[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


@dataclass
class TurnMetrics:
    turn_id: str | None = None
    turn_start_ts: int | None = None
    turn_end_ts: int | None = None
    user_message: str | None = None
    llm_requests: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    max_input_tokens: int = 0
    first_ttft_ms: int | None = None
    tool_calls: int = 0
    models: list[str] = field(default_factory=list)


def _scope_events(
    events: list[dict[str, Any]],
    since_ms: int | None,
    until_ms: int | None = None,
) -> list[dict[str, Any]]:
    """Return events in [since_ms, until_ms]. If since_ms is None, slice from last turn_start."""
    if since_ms is not None:
        if until_ms is not None:
            return [e for e in events if since_ms <= e.get("ts", 0) <= until_ms]
        return [e for e in events if e.get("ts", 0) >= since_ms]
    # Otherwise: find the last turn_start and slice from there to next session_start.
    last_turn_start_idx = None
    for i, e in enumerate(events):
        if e.get("type") == "turn_start":
            last_turn_start_idx = i
    if last_turn_start_idx is None:
        return events
    return events[last_turn_start_idx:]


def _summarize(events: list[dict[str, Any]]) -> TurnMetrics:
    m = TurnMetrics()
    for e in events:
        et = e.get("type")
        attrs = e.get("attrs") or {}
        ts = e.get("ts")
        if et == "turn_start" and m.turn_start_ts is None:
            m.turn_start_ts = ts
            m.turn_id = attrs.get("turnId") or m.turn_id
        elif et == "turn_end":
            m.turn_end_ts = ts
        elif et == "user_message" and m.user_message is None:
            content = attrs.get("content") or ""
            m.user_message = content[:200]
        elif et == "llm_request":
            m.llm_requests += 1
            it = int(attrs.get("inputTokens") or 0)
            ot = int(attrs.get("outputTokens") or 0)
            m.total_input_tokens += it
            m.total_output_tokens += ot
            if it > m.max_input_tokens:
                m.max_input_tokens = it
            ttft = attrs.get("ttft")
            if ttft is not None and m.first_ttft_ms is None:
                try:
                    m.first_ttft_ms = int(ttft)
                except (TypeError, ValueError):
                    pass
            model = attrs.get("model") or attrs.get("debugName")
            if model and model not in m.models:
                m.models.append(model)
        elif et == "tool_call":
            m.tool_calls += 1
    return m


def _rtk_gain_snapshot() -> dict[str, Any] | None:
    if shutil.which("rtk") is None:
        return None
    try:
        out = subprocess.run(
            ["rtk", "gain", "--all", "--format", "json"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if out.returncode != 0 or not out.stdout.strip():
            return {"error": out.stderr.strip() or f"exit {out.returncode}"}
        return json.loads(out.stdout)
    except Exception as exc:  # noqa: BLE001 - schema-tolerant
        return {"error": str(exc)}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, choices=["A", "C", "B", "B2"])
    parser.add_argument(
        "--log-dir",
        type=Path,
        default=None,
        help="Workspace's GitHub.copilot-chat/debug-logs dir (default: auto-detect newest)",
    )
    parser.add_argument(
        "--since",
        default=None,
        help="ISO timestamp; only events at/after this time are considered (default: last turn)",
    )
    parser.add_argument(
        "--until",
        default=None,
        help="ISO timestamp; only events at/before this time are considered (requires --since)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "results",
    )
    parser.add_argument(
        "--note", default="", help="Free-form note attached to the record"
    )
    args = parser.parse_args(argv[1:])

    log = _find_latest_debug_log(args.log_dir)
    all_logs = _collect_session_logs(log)
    since_ms: int | None = None
    until_ms: int | None = None
    if args.since:
        dt = datetime.fromisoformat(args.since)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        since_ms = int(dt.timestamp() * 1000)
    if args.until:
        dt = datetime.fromisoformat(args.until)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        until_ms = int(dt.timestamp() * 1000)

    events: list[dict[str, Any]] = []
    for p in all_logs:
        events.extend(_iter_events(p))
    events.sort(key=lambda e: e.get("ts", 0))
    scoped = _scope_events(events, since_ms, until_ms)
    metrics = _summarize(scoped)

    record = {
        "stage": args.stage,
        "collectedAt": datetime.now(timezone.utc).isoformat(),
        "sourceLog": str(log),
        "sessionLogCount": len(all_logs),
        "sessionLogs": [p.name for p in all_logs],
        "windowStart": args.since,
        "windowEnd": args.until,
        "note": args.note,
        "turn": {
            "turnId": metrics.turn_id,
            "turnStartTs": metrics.turn_start_ts,
            "turnEndTs": metrics.turn_end_ts,
            "totalDurationMs": (
                (metrics.turn_end_ts - metrics.turn_start_ts)
                if metrics.turn_start_ts and metrics.turn_end_ts
                else None
            ),
            "userMessage": metrics.user_message,
            "llmRequests": metrics.llm_requests,
            "totalInputTokens": metrics.total_input_tokens,
            "totalOutputTokens": metrics.total_output_tokens,
            "maxInputTokens": metrics.max_input_tokens,
            "firstTtftMs": metrics.first_ttft_ms,
            "toolCalls": metrics.tool_calls,
            "models": metrics.models,
        },
        "rtkGain": _rtk_gain_snapshot(),
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S_%f")[:-3]
    out_path = args.out_dir / f"stage{args.stage}-{stamp}.json"
    out_path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out_path}")
    print(
        f"  stage={args.stage} llm_requests={metrics.llm_requests} "
        f"input={metrics.total_input_tokens} output={metrics.total_output_tokens} "
        f"max_input={metrics.max_input_tokens} ttft={metrics.first_ttft_ms}ms "
        f"tool_calls={metrics.tool_calls}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
