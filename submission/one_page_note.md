# Student Issue Triage Copilot — Release 1 Note

## What We Built
A working **Hybrid AI + Deterministic Policy Triage Copilot** (`prompts/triage_system_prompt.md`, `triage_engine.py`, `server.py`, `web/index.html`, `web/engine.js`, and `eval_gold.py`) that triages the 60-issue backlog (`submission/triaged_issues.csv`) as well as live pasted tickets and uploaded CSVs. For every issue it outputs:
1. Exact **Category & Sub-category** (`taxonomy.md`), **Queue** (`Resolution`, `Initiatives`, `Route out`, `Close`), **Owner Team** (including `AQ-4 -> Content Ops Team`, `CR-3 IDE -> IDE Platform Team`, and `RO-1..4`), and a **one-line summary**.
2. **Priority (`P0–P4`), SLA deadline, explicit 5-check breakdown, and `priority_reason`**, calculating raw scores even when the 11-subcategory P0 override applies so the P0 queue remains score-ordered.
3. **Cross-issue duplicate clustering (`CLU-01`–`CLU-07`)** driving Check 4 (`Reach`) points dynamically, **uncertainty/guardrail flags** (`needs_review`), **suggested replies** for `NI-1`/`NI-2`, and **disk-persisted human-in-the-loop (HITL) overrides** (`submission/overrides.json`) with CSV export.

## Key Architectural Decisions
- **Separate Semantic Extraction from Deterministic Policy Math:** LLMs excel at semantic classification and impact evidence extraction, but drift on arithmetic, `AND`-gates, exception tables, and cross-ticket counting. Our prompt extracts only structured signals, `boundary_facts`, and a canonical `cluster_key`; deterministic Python/JS code computes queues, exception owners, duplicate `Reach`, total scores, and the 11-subcategory P0 override.
- **Multi-Provider Live LLM + Deterministic Safety Guardrails:** `triage_engine.py` supports live Gemini (`gemini-3-flash-preview` with minimal thinking / `gemini-3.5-flash-lite` fallback), OpenRouter, OpenAI, and a zero-dependency local extractor fallback. Post-LLM guardrails deterministically enforce hard thresholds (`CR-2` `video > 40m AND slides > 60`, `ID-1 <= 30s -> NI-2`, `ID-2 >= 30m idle -> NI-2`, `AQ-1` passing reference solution `-> NI-2`).
- **Campus-Locality Aware Deduplication:** Duplicate grouping merges phrasing variants within `(course, sub_category)` while scoping `RO-3` by university so separate campuses' Wi-Fi issues do not falsely escalate Reach.

## Policy Flaws & Edge Cases Noticed (Followed Rules, Flagged for v2)
1. **P0 Override Asymmetry (`ID-3` vs `RA-2`):** An active HTTP `502` blocking lab runs (`ISS-034`, `ID-3`) lands at `P1` (`1 week`, score `5`) because `ID-*` lacks an override, while out-of-sync video audio with a working transcript (`ISS-042`, `RA-2`, raw score `0`) becomes `P0` (`2 days`). *Recommendation:* Exempt mitigated issues (`Workaround = -1`) from auto-P0 and add a conditional P0 override for live-lab-blocking `ID-1/ID-2/ID-3` outages.
2. **`CR-2` Strict `AND`-Gate (`ISS-021`):** Requiring *both* `video > 40m` and `deck > 60 slides` excludes a 70-slide deck missing video duration from `CR-2`. We followed the rule (routing to `CR-3`) and flagged it via `needs_review = Yes`.
3. **Dual-Intent Tickets (`ISS-029`, `ISS-030`):** Single-label taxonomy forces one queue when an outage (`AD-1`) also triggers re-attempt asks (`RO-4`), or a unit move (`CR-4`) cites unready lab machines (`RO-3`). We route by root cause and surface secondary handoffs in `review_flag`.

## What We Left Out for v1 (and Why)
- **Direct LMS / Jira / Slack Integrations & Vector Embeddings:** Deferred to keep Release 1 lightweight, auditable, fast (~2.5s live AI; <50ms offline), and reliable without external DB dependencies.

## 2-Week Post-Launch Success Metrics
If support starts using this on Monday, we measure success after 2 weeks via:
1. **Triage Accuracy & HITL Override Rate:** `>= 92%` agreement on a stratified human-audited sample; declining override rate per sub-category.
2. **Team Bounce / Misroute Rate:** `>= 50%` reduction in tickets reassigned between teams after initial triage (`AQ-4`, `AQ-5`, `RO-3`, `CR-3`).
3. **P0 SLA Compliance & Reopen Rate:** `%` of P0s resolved within `2 days` and reduction in reopened tickets.
4. **Deflection Time (`NI-1`/`NI-2`):** Median time-to-close on non-defect queries using generated `suggested_reply` drafts.
