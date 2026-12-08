# Student Issue Triage Copilot

Hybrid AI + deterministic policy triage engine for student, instructor, and program-ops issue reports.

## What's Inside
- `triage_engine.py`: Semantic signal extractor (offline deterministic engine + live Gemini / OpenRouter / OpenAI support), boundary guardrails, cross-issue duplicate clustering, 5-check scoring, and 11-subcategory P0 overrides.
- `prompts/triage_system_prompt.md`: Structured extraction prompt and JSON schema.
- `server.py` & `web/`: Local HTTP server (`server.py`) and zero-dependency UI (`web/index.html`, `web/engine.js`, `web/data.js`) supporting live ticket triage, CSV upload/export, score-ordered P0 queue, duplicate clusters, and persistent human-in-the-loop (HITL) overrides.
- `eval_gold.py`: Self-check suite (`25/25` gold boundary cases, `8/8` unseen synthetic cases, duplicate Reach tests, guardrail recovery, and policy invariants).
- `submission/`: Exported `triaged_issues.csv` (60 rows), `summary_metrics.json`, `one_page_note.md`, `prompt_and_process_log.md`, and `chat_history.md`.

## Run Locally
```bash
# 1. Batch triage issues.csv -> submission/triaged_issues.csv
python triage_engine.py

# 2. Run gold + synthetic evaluation suite
python eval_gold.py

# 3. Start local web app (http://127.0.0.1:8000)
python server.py
```

Optional live LLM keys (set as environment variables or in `.env` — never commit keys):
```bash
export GEMINI_API_KEY="your-key"
export OPENROUTER_API_KEY="your-key"
```

## Deploy
- **Full Python + Live AI Backend (Render / Railway):**
  - Build command: *(none required — pure Python 3.11 stdlib for offline mode; optional `pip install google-genai openai` for live LLM calls)*
  - Start command: `python server.py` (binds `0.0.0.0:$PORT` automatically when `PORT` is set).
- **Standalone Static UI (GitHub Pages / Netlify):**
  - Publish directory: `web/` (`web/index.html` runs client-side via `web/engine.js` + `web/data.js` with `localStorage` persistence).
