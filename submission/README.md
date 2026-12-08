# Submission Artifacts

All outputs generated from `issues.csv` (60 issues) and verified against `eval_gold.py` (`25/25` gold + `8/8` unseen synthetic = `100%`).

## Deliverables Index

| File | Description | Key Highlights |
|---|---|---|
| [triaged_issues.csv](triaged_issues.csv) | Full 60-issue triaged export (`31` columns) | Category, sub-category, queue, owner, 5-check breakdown, `priority_reason`, `cluster_id`, `suggested_reply`, `extraction_source` |
| [summary_metrics.json](summary_metrics.json) | Machine-readable aggregate dashboard metrics | `Resolution: 42` (`26` P0s), `Initiatives: 6`, `Route out: 5`, `Close: 7`, `7` clusters, `5` flagged |
| [one_page_note.md](one_page_note.md) | Release 1 executive summary (`<= 1` page) | Architecture split, 3 policy flaws flagged (`ID-3` vs `RA-2`, `CR-2` `AND`-gate, dual-intent), 2-week launch KPIs |
| [prompt_and_process_log.md](prompt_and_process_log.md) | Prompt engineering & iteration log | Pre-prompt plan, regex/guardrail fixes caught during eval & live testing |
| [chat_history.md](chat_history.md) | Clean redacted conversation export | All user prompts, tool workflows, and assistant outputs (secrets automatically stripped) |

## Summary Snapshot

```mermaid
flowchart LR
  I["60 Raw Issues"] --> R["Resolution: 42 (26 P0 / 8 P1 / 4 P2 / 4 P3)"]
  I --> N["Initiatives: 6 (CR-3, CR-4)"]
  I --> O["Route out: 5 (RO-1..4)"]
  I --> C["Close: 7 (NI-1, NI-2)"]
```

### Duplicate Clusters Found (`CLU-01`–`CLU-07`)

| Cluster | Sub-cat | Tickets | Universities | Reach Pts | Impact on Priority |
|---|---|---|---|:---:|---|
| `CLU-01` | `ID-2` | `ISS-005, ISS-006, ISS-007` | University B, D | `+1` | Score `6` → `P1` (`1 week`) |
| `CLU-02` | `AQ-1` | `ISS-008, ISS-009, ISS-010` | University C, E | `+1` | Score `6`, `P0` via `AQ-1` override |
| `CLU-03` | `CA-2` | `ISS-012, ISS-048` | University F (whole class) | `+2` | Score `7` / `5`, `P0` via `CA-2` override |
| `CLU-04` | `CA-3` | `ISS-014, ISS-015` | University B, C | `+1` | Score `1` → `P3` (`1 month`, no override) |
| `CLU-05` | `AD-1` | `ISS-026, ISS-027, ISS-028, ISS-029` | University A, B, E (**3 unis**) | `+2` | Score `8` → **Organic `P0`** (no override) |
| `CLU-06` | `ID-4` | `ISS-032, ISS-033` | University C, D | `+1` | Score `4` → `P2` (`2 weeks`) |
| `CLU-07` | `AQ-5` | `ISS-053, ISS-054` | University B, E | `+1` | Score `7`, `P0` via `AQ-5` override |

