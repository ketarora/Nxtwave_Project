# Prompt & Build Process Log — Student Issue Triage Copilot

## Phase 1: Pre-Prompt Planning & Rule Audit (Before Writing Code)
Before prompting or coding, we audited `taxonomy.md`, `priority_policy.md`, and all 60 issues in `issues.csv` to lock the output schema, exception owner rules (`AQ-4 -> Content Ops Team`, `CR-3` IDE vs Content split, `RO-1..4`), the 11-subcategory P0 override rule, and boundary traps:
1. **Working-as-designed / user-error traps (`NI-2`):** `ISS-002` (`25-30s <= 30s`), `ISS-004` (`~40m lunch >= 30m idle`), `ISS-011` (`Get Help solution passes` vs `ISS-008` where it fails), and `ISS-052` (user skipped starting server before Preview).
2. **Disguised owners & `AND`-gates:** `ISS-053/054` (`AQ-5` per-question network error, not `RO-3`), `ISS-031/060` (`RO-3` campus-only Wi-Fi, not `ID-*`), `ISS-012/048` (`CA-2` retired notebook model, not `ID-4`), `ISS-041` (`CA-2` wrong SUM output table `450` vs `540`, not `CA-3`), `ISS-021` vs `ISS-022` (`CR-2` strict `video > 40m AND slides > 60`), and `ISS-026..029` (4 `AD-1` reports across 3 universities -> `Reach +2` -> organic `P0`).

## Phase 2: Hybrid Architecture
- **AI / Semantic Layer (`prompts/triage_system_prompt.md`):** Extracts `sub_category`, `boundary_facts` (`load_time_seconds`, `inactivity_minutes`, `video_minutes`, `deck_slides`, `reference_solution_passes`), 5 impact judgments, `cluster_key`, `one_line_summary`, `suggested_reply`, `confidence`, and `review_flag`.
- **Deterministic Policy Layer (`triage_engine.py`, `web/engine.js`):** Enforces post-LLM boundary guardrails, maps `queue` and `owner_team`, groups duplicates (scoping `RO-3` by university), sums the 5 checks, computes `priority`/`deadline`/`priority_reason`, and applies the 11-subcategory P0 override.

## Phase 3: Bugs Caught & Fixed Across Iterations
1. **Substring & Regex Traps:** Word-boundary `\blocked\b` prevented `"will be blocked"` (`ISS-012`) from misrouting to `RA-3`; numeric duration/slide parsers replaced rigid literals so `<10s` (`8 seconds`), `>30s` (`45 seconds`), `35m` idle, and exact `40m + 60 slides` boundaries work across unseen phrasing.
2. **`CA-3` Workaround Bug (`ISS-047`):** Stopped granting automatic `-1` workaround to all `CA-3` issues so unreadable classroom projector fonts (`ISS-047`) stay `Workaround = 0` (`P1`, score `5`) while benign text typos (`ISS-014/015`) retain `-1`.
3. **Unseen `AD-1` Phrasing & HITL Persistence:** Endpoint testing with `"Module Quiz 3 closed on its own at 9 minutes"` revealed `"closed on its own"` missing from `AD-1` triggers — fixed in both Python and JS. Upgraded `server.py` so HITL overrides persist across restarts and new-issue re-clustering (`submission/overrides.json`).
4. **Live LLM Model Availability & JSON Robustness:** Testing live keys showed `gemini-2.5-flash` deprecated (`404`) and free-tier OpenRouter reasoning models needing higher token budgets / balanced JSON parsing. Wired `gemini-3-flash-preview` (`thinking_level: "MINIMAL"`) with `gemini-3.5-flash-lite` fallback + OpenRouter free-tier fallback + live `/api/eval`.

## Phase 4: Final Verification (`eval_gold.py` + Live Tests)
- **Gold Boundary Set (`issues.csv`):** `25 / 25 (100.0%)`
- **Unseen Synthetic Generalization:** `7 / 7 (100.0%)` + 3-uni duplicate Reach escalation, `RO-3` campus isolation, mocked faulty-LLM guardrail recovery, and all 60-row policy/P0-sort invariants.
- **60-Issue Export (`submission/triaged_issues.csv`):** `Resolution = 42` (`P0 = 26`, `P1 = 8`, `P2 = 4`, `P3 = 4`), `Initiatives = 6`, `Route out = 5`, `Close = 7`, `Duplicate Clusters = 7` (`CLU-01`–`CLU-07`).
