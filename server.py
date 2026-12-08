"""
Zero-dependency stdlib HTTP server for Student Issue Triage Copilot.
Serves web/ static assets and JSON/CSV API backed by triage_engine.py,
with disk-persisted human-in-the-loop overrides (submission/overrides.json)
and session issue state (submission/session_issues.json).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import mimetypes
import os
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import urlparse

from triage_engine import (
    LEARNING_IMPACT_POINTS,
    P0_OVERRIDE_SUBCATEGORIES,
    TAXONOMY,
    _classify_with_llm,
    _detect_signals_local,
    compute_reach_points,
    format_priority_reason,
    get_owner_team,
    get_provider_status,
    get_queue,
    score_to_priority_and_deadline,
    summarize_results,
    triage_batch,
)

ROOT = Path(__file__).parent
WEB_DIR = ROOT / "web"
ISSUES_CSV = ROOT / "issues.csv"
PROMPT_MD = ROOT / "prompts" / "triage_system_prompt.md"
SUBMISSION_DIR = ROOT / "submission"
OVERRIDES_FILE = SUBMISSION_DIR / "overrides.json"
SESSION_STATE_FILE = SUBMISSION_DIR / "session_issues.json"

_raw_issues: List[Dict[str, str]] = []
_overrides: Dict[str, Dict[str, Any]] = {}
_triaged_cache: List[Dict[str, Any]] = []
_llm_signal_cache: Dict[str, Dict[str, Any]] = {}


def _load_json_file(path: Path, default: Any) -> Any:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default
    return default


def _save_json_file(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _apply_override_to_row(target: Dict[str, Any], req: Dict[str, Any]) -> Dict[str, Any]:
    sub_cat = req.get("sub_category", "")
    if sub_cat not in TAXONOMY:
        raise ValueError(f"Invalid sub_category: {sub_cat}")

    meta = TAXONOMY[sub_cat]
    queue = get_queue(sub_cat)
    is_ide_feature = bool(req.get("is_ide_feature", False))
    owner = get_owner_team(sub_cat, is_ide_feature)

    target["category"] = meta["category"]
    target["sub_category"] = sub_cat
    target["queue"] = queue
    target["owner_team"] = owner

    if queue == "Resolution":
        pts_li = LEARNING_IMPACT_POINTS.get(req.get("learning_impact", "Major"), 1)
        pts_so = 3 if req.get("student_outcomes") else 0
        pts_lc = 2 if req.get("live_class") else 0
        cluster_size = int(target.get("cluster_size") or 1)
        unis = [
            u.strip()
            for u in str(target.get("cluster_universities") or "").split(",")
            if u.strip() and u.strip() != "-"
        ]
        class_wide = bool(req.get("class_wide_reach", False))
        pts_rc = compute_reach_points(cluster_size, len(unis), class_wide)
        pts_wa = -1 if req.get("workaround") else 0
        total = pts_li + pts_so + pts_lc + pts_rc + pts_wa
        base_prio, base_dl = score_to_priority_and_deadline(total)
        ov = sub_cat in P0_OVERRIDE_SUBCATEGORIES
        priority = "P0" if ov else base_prio
        deadline = "2 days" if ov else base_dl

        target["pts_learning_impact"] = pts_li
        target["pts_student_outcomes"] = pts_so
        target["pts_live_class"] = pts_lc
        target["pts_reach"] = pts_rc
        target["pts_workaround"] = pts_wa
        target["total_score"] = total
        target["override_applied"] = "Yes" if ov else "No"
        target["priority"] = priority
        target["deadline"] = deadline
        target["priority_reason"] = format_priority_reason(
            pts_li, pts_so, pts_lc, pts_rc, pts_wa,
            total, priority, ov, cluster_size, len(unis), class_wide,
        )
    else:
        for k in [
            "pts_learning_impact", "pts_student_outcomes", "pts_live_class",
            "pts_reach", "pts_workaround", "total_score",
        ]:
            target[k] = ""
        target["override_applied"] = "No"
        target["priority"] = "-"
        target["deadline"] = "Monthly" if queue == "Initiatives" else "-"
        target["priority_reason"] = (
            "Initiatives list (no SLA deadline; planned monthly)." if queue == "Initiatives"
            else f"Routed out to {owner} (no Resolution priority)." if queue == "Route out"
            else "No action needed; close (reply if question or missed step)."
        )

    if req.get("one_line_summary"):
        target["one_line_summary"] = str(req["one_line_summary"]).strip()
    if "suggested_reply" in req:
        target["suggested_reply"] = str(req.get("suggested_reply") or "").strip()
    target["needs_review"] = "No"
    target["extraction_source"] = "human-override"
    note = str(req.get("reviewer_note") or "").strip()
    target["review_flag"] = f"Human-corrected{': ' + note if note else ''}"
    return target


def _signal_cache_key(row: Dict[str, str], provider: str) -> str:
    return f"{provider}::{(row.get('course') or '').strip()}::{(row.get('raw_text') or '').strip()}"


def _smart_triage(
    rows: List[Dict[str, str]],
    target_issue_id: str | None = None,
    use_llm: bool = False,
    provider: str = "auto",
) -> List[Dict[str, Any]]:
    """
    Runs LLM extraction ONLY for the target new issue (or un-cached rows),
    reusing cached/local signals for existing rows so interactive triage is fast.
    """
    if not use_llm or provider == "local":
        return triage_batch(rows, use_llm=False, provider="local")

    def smart_extractor(row: Dict[str, str]) -> Dict[str, Any]:
        ck = _signal_cache_key(row, provider)
        if ck in _llm_signal_cache:
            return dict(_llm_signal_cache[ck])
        if target_issue_id is not None and row.get("issue_id") != target_issue_id:
            sig = _detect_signals_local(row)
            sig["_extraction_source"] = "deterministic-local"
            return sig
        sig = _classify_with_llm(row, provider=provider)
        if sig is not None:
            _llm_signal_cache[ck] = dict(sig)
            return sig
        sig = _detect_signals_local(row)
        sig["_extraction_source"] = "deterministic-local (LLM fallback)"
        return sig

    return triage_batch(rows, use_llm=True, provider=provider, llm_extractor=smart_extractor)


def _recompute_cache(target_issue_id: str | None = None, use_llm: bool = False, provider: str = "auto") -> None:
    global _triaged_cache
    triaged = _smart_triage(_raw_issues, target_issue_id=target_issue_id, use_llm=use_llm, provider=provider)
    for row in triaged:
        iid = row["issue_id"]
        if iid in _overrides:
            try:
                _apply_override_to_row(row, _overrides[iid])
            except ValueError:
                pass
    _triaged_cache = triaged


def load_persisted_state() -> None:
    global _raw_issues, _overrides
    _overrides = _load_json_file(OVERRIDES_FILE, {})
    saved_issues = _load_json_file(SESSION_STATE_FILE, None)
    if isinstance(saved_issues, list) and saved_issues:
        _raw_issues = saved_issues
    else:
        with ISSUES_CSV.open("r", encoding="utf-8-sig", newline="") as f:
            _raw_issues = list(csv.DictReader(f))
    _recompute_cache()


def reset_to_base_issues() -> None:
    global _raw_issues, _overrides
    _overrides = {}
    if OVERRIDES_FILE.exists():
        OVERRIDES_FILE.unlink()
    if SESSION_STATE_FILE.exists():
        SESSION_STATE_FILE.unlink()
    with ISSUES_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        _raw_issues = list(csv.DictReader(f))
    _recompute_cache()


load_persisted_state()


def _apply_override(issue_id: str, req: Dict[str, Any]) -> Dict[str, Any]:
    target = next((x for x in _triaged_cache if x["issue_id"] == issue_id), None)
    if not target:
        raise KeyError(f"Issue not found: {issue_id}")
    _apply_override_to_row(target, req)
    _overrides[issue_id] = req
    _save_json_file(OVERRIDES_FILE, _overrides)
    return target


def _extract_uploaded_csv(raw: bytes, content_type: str) -> str:
    if "multipart/form-data" in content_type and "boundary=" in content_type:
        boundary = content_type.split("boundary=")[-1].strip().strip('"').encode("utf-8")
        parts = raw.split(b"--" + boundary)
        for p in parts:
            if b"filename=" in p:
                if b"\r\n\r\n" in p:
                    payload = p.split(b"\r\n\r\n", 1)[1]
                elif b"\n\n" in p:
                    payload = p.split(b"\n\n", 1)[1]
                else:
                    continue
                payload = payload.rstrip(b"\r\n-")
                return payload.decode("utf-8-sig", errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


class CopilotHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep server stdout clean

    def _send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(
        self,
        data: bytes,
        content_type: str,
        status: int = 200,
        extra_headers: Dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0"))
        return self.rfile.read(length)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/" or path == "/index.html":
            self._send_bytes((WEB_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/api/health":
            self._send_json({
                "status": "ok",
                "count": len(_triaged_cache),
                "overrides_count": len(_overrides),
                "llm_configured": get_provider_status(),
            })
            return
        if path == "/api/issues":
            self._send_json({
                "issues": _triaged_cache,
                "summary": summarize_results(_triaged_cache),
                "overrides": _overrides,
                "llm_configured": get_provider_status(),
                "taxonomy": TAXONOMY,
                "prompt": PROMPT_MD.read_text(encoding="utf-8") if PROMPT_MD.exists() else "",
            })
            return
        if path == "/api/overrides":
            self._send_json({"overrides": _overrides, "count": len(_overrides)})
            return
        if path == "/api/export.csv":
            buf = io.StringIO()
            if _triaged_cache:
                writer = csv.DictWriter(buf, fieldnames=list(_triaged_cache[0].keys()))
                writer.writeheader()
                writer.writerows(_triaged_cache)
            self._send_bytes(
                buf.getvalue().encode("utf-8"),
                "text/csv; charset=utf-8",
                extra_headers={"Content-Disposition": "attachment; filename=triaged_issues.csv"},
            )
            return

        rel = path.lstrip("/")
        if rel.startswith("web/"):
            rel = rel[4:]
        file_path = (WEB_DIR / rel).resolve()
        if file_path.is_file() and str(file_path).startswith(str(WEB_DIR.resolve())):
            ctype, _ = mimetypes.guess_type(str(file_path))
            self._send_bytes(file_path.read_bytes(), ctype or "application/octet-stream")
            return
        self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        raw = self._read_body()

        if path == "/api/triage":
            try:
                req = json.loads(raw.decode("utf-8"))
            except Exception:
                self._send_json({"error": "Invalid JSON body"}, status=400)
                return
            text = (req.get("raw_text") or "").strip()
            if not text:
                self._send_json({"error": "raw_text is required"}, status=400)
                return
            row = {
                "issue_id": (req.get("issue_id") or "").strip() or f"NEW-{len(_raw_issues) + 1:03d}",
                "channel": req.get("channel", "In-app feedback"),
                "reported_at": req.get("reported_at", "2026-12-08 16:00"),
                "reporter_role": req.get("reporter_role", "student"),
                "university": req.get("university", "University A"),
                "course": req.get("course", "Python Programming"),
                "raw_text": text,
            }
            provider = str(req.get("provider") or "auto").lower()
            use_llm = bool(req.get("use_llm")) or provider in ("auto", "gemini", "openrouter", "openai")
            if provider == "local":
                use_llm = False
            elif "use_llm" in req and not req.get("use_llm"):
                use_llm = False

            if req.get("add_to_queue", True):
                _raw_issues.append(row)
                _save_json_file(SESSION_STATE_FILE, _raw_issues)
                _recompute_cache(target_issue_id=row["issue_id"], use_llm=use_llm, provider=provider)
                triaged_item = next((x for x in reversed(_triaged_cache) if x["issue_id"] == row["issue_id"]), _triaged_cache[-1])
            else:
                combined = list(_raw_issues) + [row]
                triaged_item = _smart_triage(combined, target_issue_id=row["issue_id"], use_llm=use_llm, provider=provider)[-1]

            self._send_json({
                "result": triaged_item,
                "summary": summarize_results(_triaged_cache),
                "issues": _triaged_cache,
                "overrides": _overrides,
            })
            return

        if path.startswith("/api/override/"):
            issue_id = path.split("/api/override/", 1)[1]
            try:
                req = json.loads(raw.decode("utf-8"))
                updated = _apply_override(issue_id, req)
                self._send_json({
                    "result": updated,
                    "summary": summarize_results(_triaged_cache),
                    "issues": _triaged_cache,
                    "overrides": _overrides,
                })
            except ValueError as e:
                self._send_json({"error": str(e)}, status=400)
            except KeyError as e:
                self._send_json({"error": str(e)}, status=404)
            except Exception as e:
                self._send_json({"error": f"Invalid request: {e}"}, status=400)
            return

        if path == "/api/upload":
            ctype = self.headers.get("Content-Type", "")
            text = _extract_uploaded_csv(raw, ctype)
            rows = list(csv.DictReader(io.StringIO(text)))
            if not rows or "raw_text" not in rows[0]:
                self._send_json({"error": "CSV must contain a raw_text column"}, status=400)
                return
            _overrides.clear()
            if OVERRIDES_FILE.exists():
                OVERRIDES_FILE.unlink()
            _raw_issues[:] = rows
            _save_json_file(SESSION_STATE_FILE, _raw_issues)
            _recompute_cache()
            self._send_json({
                "issues": _triaged_cache,
                "summary": summarize_results(_triaged_cache),
                "overrides": _overrides,
            })
            return

        if path == "/api/reset":
            reset_to_base_issues()
            self._send_json({
                "issues": _triaged_cache,
                "summary": summarize_results(_triaged_cache),
                "overrides": _overrides,
            })
            return

        if path == "/api/eval":
            try:
                import eval_gold
                with ISSUES_CSV.open("r", encoding="utf-8-sig", newline="") as f:
                    base_rows = list(csv.DictReader(f))
                base_res = {r["issue_id"]: r for r in triage_batch(base_rows)}
                gold_results = []
                for iid, exp in eval_gold.GOLD_CASES.items():
                    r = base_res[iid]
                    act = (r["sub_category"], r["queue"], r["owner_team"], r["priority"], r["override_applied"])
                    gold_results.append({"issue_id": iid, "pass": act == exp, "expected": list(exp), "actual": list(act)})

                syn_rows = [row for row, _ in eval_gold.UNSEEN_SYNTHETIC_CASES]
                syn_map = {r["issue_id"]: r for r in triage_batch(syn_rows)}
                syn_results = []
                for row, exp in eval_gold.UNSEEN_SYNTHETIC_CASES:
                    iid = row["issue_id"]
                    r = syn_map[iid]
                    act = (r["sub_category"], r["queue"], r["owner_team"], r["priority"], r["override_applied"])
                    syn_results.append({"issue_id": iid, "pass": act == exp, "expected": list(exp), "actual": list(act)})

                self._send_json({
                    "gold_passed": sum(1 for x in gold_results if x["pass"]),
                    "gold_total": len(gold_results),
                    "synthetic_passed": sum(1 for x in syn_results if x["pass"]),
                    "synthetic_total": len(syn_results),
                    "gold_results": gold_results,
                    "synthetic_results": syn_results,
                })
            except Exception as e:
                self._send_json({"error": str(e)}, status=500)
            return

        self._send_json({"error": "Not found"}, status=404)


class ExclusiveHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    print(f"Student Issue Triage Copilot running at http://{host}:{port}", flush=True)
    ExclusiveHTTPServer((host, port), CopilotHandler).serve_forever()


if __name__ == "__main__":
    default_port = int(os.getenv("PORT", "8000"))
    default_host = "0.0.0.0" if os.getenv("PORT") else "127.0.0.1"
    parser = argparse.ArgumentParser(description="Student Issue Triage Copilot HTTP Server")
    parser.add_argument("--host", default=default_host)
    parser.add_argument("--port", type=int, default=default_port)
    args = parser.parse_args()
    run_server(host=args.host, port=args.port)
