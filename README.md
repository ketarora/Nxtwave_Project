# Student Issue Triage Copilot

> Hybrid AI + deterministic policy triage copilot for student, instructor, and program-ops tickets — separating semantic extraction from policy math, duplicate Reach aggregation, and P0 overrides.

![Batch Results and Owner Routing](assets/triage-results-chart.png)

## Architecture (Compact Pipeline)

```mermaid
flowchart LR
  A["Raw Ticket / CSV"] --> B["AI / Local Extractor (Signals + Facts)"]
  B --> C["Boundary Guardrails (CR-2 AND / NI-2)"]
  C --> D["Duplicate Clustering (Reach Pts)"]
  D --> E["Policy Engine (Queue, Owner, P0, SLA)"]
```

- **AI / Semantic Layer ([prompts/triage_system_prompt.md](prompts/triage_system_prompt.md)):** Extracts `sub_category`, boundary measurements (`load_time_seconds`, `inactivity_minutes`, `video_minutes`, `deck_slides`, `reference_solution_passes`), 5 impact signals, `cluster_key`, and `suggested_reply` via **Gemini** (`gemini-3-flash-preview`), **OpenRouter**, **OpenAI**, or zero-dependency offline fallback.
- **Deterministic Policy Layer ([triage_engine.py](triage_engine.py) & [web/engine.js](web/engine.js)):** Enforces strict `AND`-gates and thresholds, assigns exception owners (`AQ-4 -> Content Ops Team`, `CR-3 IDE -> IDE Platform Team`), aggregates cross-ticket `Reach`, sums the 5 checks, applies the 11-subcategory P0 override, and outputs policy §4 `priority_reason`.

<details>
<summary>Queue & Priority Decision Flow (click to expand)</summary>

```mermaid
flowchart LR
  S["Sub-category (30)"] --> R["Resolution (22): 5-Check Score + 11 P0 Overrides"]
  S --> I["Initiatives (CR-3, CR-4): Monthly"]
  S --> O["Route out (RO-1..4): Named Team"]
  S --> C["Close (NI-1, NI-2): Reply if needed"]
```

</details>

---

## Key Results (`issues.csv` · 60 Tickets + Eval Suite)

| Metric / Check | Result | Details |
|---|---|---|
| **Gold Boundary Suite (`eval_gold.py`)** | **25 / 25 (100%)** | `NI-2` thresholds, `CR-2` `AND`-gate, `AQ-5` vs `RO-3`, exception owners |
| **Unseen Synthetic Cases** | **8 / 8 (100%)** | Exact `40m + 60` boundary, `<10s` / `>30s` IDE open, `35m` idle, `RA-2` no sound |
| **Clustering & Guardrail Invariants** | **100% Pass** | 3-uni Reach `+2` escalation, `RO-3` campus isolation, faulty-LLM recovery |
| **Queue Distribution (60 Issues)** | `42 / 6 / 5 / 7` | `Resolution: 42`, `Initiatives: 6`, `Route out: 5`, `Close: 7` |
| **Priority Tiers (Resolution = 42)** | `26 / 8 / 4 / 4` | `P0: 26` (`2d`), `P1: 8` (`1w`), `P2: 4` (`2w`), `P3: 4` (`1m`) |
| **Duplicate Clusters Detected** | **7 Clusters** | `CLU-01`–`CLU-07` (`18` clustered reports; `CLU-05` hits 3 unis → organic `P0`) |
| **Boundary / Dual-Intent Flags** | **5 Flagged** | `ISS-021`, `ISS-029`, `ISS-030`, `ISS-034`, `ISS-050` |

### Sample Top P0 Queue & Tricky Boundary Catches

| Issue | Sub-cat | Score (`[LI,SO,LC,RC,WA]`) | Override | Owner Team | Why It Matters |
|---|---|---:|:---:|---|---|
| `ISS-036` | `AQ-4` | **10** `[3,3,2,2,0]` | Yes | Content Ops Team | Exception owner (`AQ-4` != Subject Content) |
| `ISS-026`–`029` | `AD-1` | **8** `[3,3,0,2,0]` | No | Learning Portal Team | `CLU-05`: 4 reports / 3 unis → Reach `+2` organic `P0`; `ISS-029` flagged dual-intent |
| `ISS-012` / `048` | `CA-2` | **7** `[3,0,2,2,0]` | Yes | Subject Content Team | Retired `text-davinci-003` notebook = `CA-2`, not `ID-4` |
| `ISS-053` / `054` | `AQ-5` | **7** `[3,3,0,1,0]` | Yes | Subject Content Team | `"Network error"` on single question only (`CLU-07`), not `RO-3` |
| `ISS-021` | `CR-3` | `-` | No | Curriculum Team | `70` slides without `>40m` video fails `CR-2` `AND`-gate (flagged) |
| `ISS-011` | `NI-2` | `-` | No | Support Team | `"Get Help solution passes"` → student bug, not `AQ-1` |

---

## Web App Screenshots (Dual Light & Dark Theme)

### 1. Live Triage, 5-Check Breakdown & Guardrail Flags (Light / Dark)
<table>
  <tr>
    <td><strong>Light Mode</strong><br><img src="assets/ui-live-triage.png" alt="Live Triage UI (Light Mode)" /></td>
    <td><strong>Dark Mode</strong><br><img src="assets/ui-live-triage-dark.png" alt="Live Triage UI (Dark Mode)" /></td>
  </tr>
</table>

### 2. Dashboard, Duplicate Clusters & Score-Ordered P0 Queue
![Dashboard and P0 Queue](assets/ui-dashboard-p0.png)

### 3. Full Queue & Persistent Human-in-the-Loop (HITL) Overrides
![All Issues and HITL Table](assets/ui-queue-hitl.png)

---

## Quickstart & Deployment

```bash
# 1. Triage issues.csv -> submission/triaged_issues.csv & summary_metrics.json
python triage_engine.py

# 2. Run self-check evaluation (25 gold + 8 synthetic + invariants)
python eval_gold.py

# 3. Launch web app (http://127.0.0.1:8000)
python server.py
```

- **Live LLM keys (optional):** Set `GEMINI_API_KEY` or `OPENROUTER_API_KEY` in environment or `.env` (never committed; `api_key` and `.env` are gitignored).
- **Deploy full backend (Render / Railway):** Run `python server.py` (auto-binds `0.0.0.0:$PORT`; `pip install google-genai openai` optional for live LLM calls).
- **Deploy static UI (Netlify / GitHub Pages):** Publish `web/` (`web/index.html`, `web/engine.js`, `web/data.js`).

## Submission Deliverables
See [submission/README.md](submission/README.md) for the index of all exported CSV, metrics, release note, process log, and redacted chat history files.
