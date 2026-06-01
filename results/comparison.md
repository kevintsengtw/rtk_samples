# RTK × Copilot — Stage A vs Stage C

- Stage A runs: **3**
- Stage C runs: **3**

| Metric | A median (min–max) | C median (min–max) | Δ (C vs A) |
|---|---|---|---|
| Total Prompt Tokens (tokens) | 2450216 (2440098–3038030) | 2448379 (2202012–3679653) | -0.1% |
| Max Prompt Tokens (single request) (tokens) | 120004 (112536–123372) | 114357 (57793–125865) | -4.7% |
| Total Completion Tokens (tokens) | 48959 (47698–53362) | 38576 (38221–58190) | -21.2% |
| LLM Requests in Turn (count) | 63 (63–68) | 51 (49–66) | -19.0% |
| Tool Calls (count) | 83 (81–86) | 78 (66–90) | -6.0% |
| First TTFT (ms) | 2032 (1737–2312) | 2066 (437–2557) | +1.7% |
| Turn Duration (ms) | 966319 (843682–1155674) | 736474 (675349–1018075) | -23.8% |

## rtk gain (sample, latest Stage C run)
```json
{
  "summary": {
    "total_commands": 10,
    "total_input": 190,
    "total_output": 83,
    "total_saved": 107,
    "avg_savings_pct": 56.315789473684205,
    "total_time_ms": 25096,
    "avg_time_ms": 2509
  },
  "daily": [
    {
      "date": "2026-05-29",
      "commands": 10,
      "input_tokens": 190,
      "output_tokens": 83,
      "saved_tokens": 107,
      "savings_pct": 56.315789473684205,
      "total_time_ms": 25096,
      "avg_time_ms": 2509
    }
  ],
  "weekly": [
    {
      "week_start": "2026-05-25",
      "week_end": "2026-05-31",
      "commands": 10,
      "input_tokens": 190,
      "output_tokens": 83,
      "saved_tokens": 107,
      "savings_pct": 56.315789473684205,
      "total_time_ms": 25096,
      "avg_time_ms": 2509
    }
  ],
  "monthly": [
    {
      "month": "2026-05",
      "commands": 10,
      "input_tokens": 190,
      "output_tokens": 83,
      "saved_tokens": 107,
      "savings_pct": 56.315789473684205,
      "total_time_ms": 25096,
      "avg_time_ms": 2509
    }
  ]
}
```

## Per-run breakdown

### Stage A
| collectedAt | input | output | maxInput | ttft (ms) | tool_calls |
|---|---|---|---|---|---|
| 2026-05-29T08:48:41.329274+00:00 | 3038030 | 53362 | 112536 | 1737 | 86 |
| 2026-05-29T09:06:58.461370+00:00 | 2450216 | 47698 | 120004 | 2032 | 81 |
| 2026-05-29T09:21:23.226260+00:00 | 2440098 | 48959 | 123372 | 2312 | 83 |

### Stage C
| collectedAt | input | output | maxInput | ttft (ms) | tool_calls |
|---|---|---|---|---|---|
| 2026-05-29T10:12:42.905295+00:00 | 2202012 | 38576 | 57793 | 437 | 66 |
| 2026-05-29T10:27:39.806384+00:00 | 2448379 | 38221 | 114357 | 2066 | 78 |
| 2026-05-29T10:45:31.143893+00:00 | 3679653 | 58190 | 125865 | 2557 | 90 |

