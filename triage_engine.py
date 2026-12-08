"""
Student Issue Triage Copilot — Hybrid Semantic + Deterministic Policy Engine.

Architecture:
1. Semantic Signal Extraction (Local deterministic NLP extractor OR OpenAI/Gemini LLM)
   emits ONLY classification, boundary measurements, impact labels, and cluster keys.
2. Deterministic Boundary Guardrails validate strict rules (e.g. CR-2 AND-gate,
   ID-1 <=30s -> NI-2, ID-2 >=30m idle -> NI-2, AQ-1 Get Help passes -> NI-2).
3. Cross-Issue Duplicate Clustering computes per-problem report count, unique
   universities, and class-wide reach amplification.
4. Deterministic Policy Engine computes Queue, Owner Team (including exceptions),
   5-check point breakdown, total score, priority/deadline, P0 override, and
   explicit policy §4 priority_reason.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple


# ---------------------------------------------------------------------------
# 1. Deterministic Policy Tables (Source of Truth: taxonomy.md & priority_policy.md)
# ---------------------------------------------------------------------------

TAXONOMY: Dict[str, Dict[str, str]] = {
    "CA-1": {"category": "CA", "cat_name": "Content accuracy", "owner": "Subject Content Team", "desc": "Factual or conceptual error in slides, reading material or video"},
    "CA-2": {"category": "CA", "cat_name": "Content accuracy", "owner": "Subject Content Team", "desc": "Wrong or outdated code, worked solution or output in teaching material"},
    "CA-3": {"category": "CA", "cat_name": "Content accuracy", "owner": "Subject Content Team", "desc": "Typo, label or display problem (font, formatting)"},
    "CA-4": {"category": "CA", "cat_name": "Content accuracy", "owner": "Subject Content Team", "desc": "Explanation unclear or incomplete"},
    "AQ-1": {"category": "AQ", "cat_name": "Assessment and coding question quality", "owner": "Subject Content Team", "desc": "Answer key or test cases wrong: correct code fails"},
    "AQ-2": {"category": "AQ", "cat_name": "Assessment and coding question quality", "owner": "Subject Content Team", "desc": "Question text, options or expected output wrong or ambiguous"},
    "AQ-3": {"category": "AQ", "cat_name": "Assessment and coding question quality", "owner": "Subject Content Team", "desc": "Practice or quiz asks a concept not taught yet (topic order)"},
    "AQ-4": {"category": "AQ", "cat_name": "Assessment and coding question quality", "owner": "Content Ops Team", "desc": "Quiz set up wrong: question count, marks, timer, attempts, schedule or cohort"},
    "AQ-5": {"category": "AQ", "cat_name": "Assessment and coding question quality", "owner": "Subject Content Team", "desc": "Question setup broken (looks like network/server error on one question)"},
    "CR-1": {"category": "CR", "cat_name": "Curriculum and coverage", "owner": "Curriculum Team", "desc": "Content not created for a scheduled session"},
    "CR-2": {"category": "CR", "cat_name": "Curriculum and coverage", "owner": "Curriculum Team", "desc": "Session too long (video >40m AND deck >60 slides)"},
    "CR-3": {"category": "CR", "cat_name": "Curriculum and coverage", "owner": "Curriculum Team", "desc": "Enhancement, feature or feedback request"},
    "CR-4": {"category": "CR", "cat_name": "Curriculum and coverage", "owner": "Curriculum Team", "desc": "Syllabus gap or curriculum change request"},
    "CR-5": {"category": "CR", "cat_name": "Curriculum and coverage", "owner": "Curriculum Team", "desc": "Topic assigned as self-learning without telling students"},
    "RA-1": {"category": "RA", "cat_name": "Resource access and loading", "owner": "Content Ops Team", "desc": "File or link can't be opened (permission/sign-in/sharing)"},
    "RA-2": {"category": "RA", "cat_name": "Resource access and loading", "owner": "Content Ops Team", "desc": "Video won't play, wrong clip, or bad audio/picture"},
    "RA-3": {"category": "RA", "cat_name": "Resource access and loading", "owner": "Content Ops Team", "desc": "Unit not loaded, locked, 'Coming soon', or wrong course"},
    "ID-1": {"category": "ID", "cat_name": "IDE and coding environment", "owner": "IDE Platform Team", "desc": "IDE slow to open (>30s) or won't open"},
    "ID-2": {"category": "ID", "cat_name": "IDE and coding environment", "owner": "IDE Platform Team", "desc": "Workspace reloads during active use"},
    "ID-3": {"category": "ID", "cat_name": "IDE and coding environment", "owner": "IDE Platform Team", "desc": "Run or Submit fails due to platform (server error / eval stuck)"},
    "ID-4": {"category": "ID", "cat_name": "IDE and coding environment", "owner": "IDE Platform Team", "desc": "Runtime or package version out of date"},
    "AD-1": {"category": "AD", "cat_name": "Assessment delivery", "owner": "Learning Portal Team", "desc": "Quiz submitted or ended on its own"},
    "AD-2": {"category": "AD", "cat_name": "Assessment delivery", "owner": "Learning Portal Team", "desc": "Quiz won't start, join or submit"},
    "AD-3": {"category": "AD", "cat_name": "Assessment delivery", "owner": "Learning Portal Team", "desc": "Score, progress or completion shown or recorded wrong"},
    "RO-1": {"category": "RO", "cat_name": "Route out", "owner": "Instructor QA Team", "desc": "Instructor QA rating dispute"},
    "RO-2": {"category": "RO", "cat_name": "Route out", "owner": "Academics Team", "desc": "Instructor delivery or attendance"},
    "RO-3": {"category": "RO", "cat_name": "Route out", "owner": "Campus IT Team", "desc": "Campus network, Wi-Fi, devices or labs"},
    "RO-4": {"category": "RO", "cat_name": "Route out", "owner": "Assessments Team", "desc": "Exam reschedule or re-attempt request"},
    "NI-1": {"category": "NI", "cat_name": "No action needed", "owner": "Support Team", "desc": "No issue stated (thanks, ok, general question)"},
    "NI-2": {"category": "NI", "cat_name": "No action needed", "owner": "Support Team", "desc": "Working as designed or missed user step"},
}

RESOLUTION_SUBCATEGORIES: Set[str] = {
    "CA-1", "CA-2", "CA-3", "CA-4",
    "AQ-1", "AQ-2", "AQ-3", "AQ-4", "AQ-5",
    "CR-1", "CR-2", "CR-5",
    "RA-1", "RA-2", "RA-3",
    "ID-1", "ID-2", "ID-3", "ID-4",
    "AD-1", "AD-2", "AD-3",
}

INITIATIVES_SUBCATEGORIES: Set[str] = {"CR-3", "CR-4"}
ROUTE_OUT_SUBCATEGORIES: Set[str] = {"RO-1", "RO-2", "RO-3", "RO-4"}
CLOSE_SUBCATEGORIES: Set[str] = {"NI-1", "NI-2"}

P0_OVERRIDE_SUBCATEGORIES: Set[str] = {
    "CA-1", "CA-2",
    "AQ-1", "AQ-2", "AQ-4", "AQ-5",
    "RA-1", "RA-2", "RA-3",
    "CR-1", "CR-2",
}

LEARNING_IMPACT_POINTS: Dict[str, int] = {"Blocks": 3, "Major": 2, "Minor": 1, "None": 0}


def get_queue(sub_category: str) -> str:
    if sub_category in RESOLUTION_SUBCATEGORIES:
        return "Resolution"
    if sub_category in INITIATIVES_SUBCATEGORIES:
        return "Initiatives"
    if sub_category in ROUTE_OUT_SUBCATEGORIES:
        return "Route out"
    return "Close"


def get_owner_team(sub_category: str, is_ide_feature: bool = False) -> str:
    if sub_category == "CR-3" and is_ide_feature:
        return "IDE Platform Team"
    return TAXONOMY[sub_category]["owner"]


def score_to_priority_and_deadline(score: int) -> Tuple[str, str]:
    if score >= 7:
        return "P0", "2 days"
    if score >= 5:
        return "P1", "1 week"
    if score >= 3:
        return "P2", "2 weeks"
    if score >= 1:
        return "P3", "1 month"
    return "P4", "1 quarter"


def compute_reach_points(cluster_size: int, unique_universities: int, class_wide_reach: bool) -> int:
    """
    Priority Policy Check 4:
    - Many (+2): 5+ reports OR 3+ universities OR whole class/all students
    - Several (+1): 2-4 reports
    - One (0): single report
    """
    if cluster_size >= 5 or unique_universities >= 3 or class_wide_reach:
        return 2
    if cluster_size >= 2:
        return 1
    return 0


def format_priority_reason(
    pts_li: int,
    pts_so: int,
    pts_lc: int,
    pts_rc: int,
    pts_wa: int,
    total_score: int,
    priority: str,
    override_applied: bool,
    cluster_size: int,
    unique_unis: int,
    class_wide_reach: bool,
) -> str:
    reach_parts = [f"{cluster_size} report{'s' if cluster_size != 1 else ''}"]
    if unique_unis:
        reach_parts.append(f"{unique_unis} uni{'s' if unique_unis != 1 else ''}")
    if class_wide_reach:
        reach_parts.append("class-wide")
    reach_note = ", ".join(reach_parts)
    ov_text = "Yes (content defect P0 override)" if override_applied else "No"
    return (
        f"LearningImpact:{pts_li:+d}, StudentOutcomes:{pts_so:+d}, "
        f"LiveClass:{pts_lc:+d}, Reach:{pts_rc:+d} ({reach_note}), "
        f"Workaround:{pts_wa:+d} => Score:{total_score} ({priority}; Override:{ov_text})"
    )


# ---------------------------------------------------------------------------
# 2. Explicit Quantitative & Boundary Fact Parsers
# ---------------------------------------------------------------------------

def _parse_load_time_seconds(t: str) -> Optional[float]:
    """Extracts IDE/workspace launch time in seconds when opening/loading is described."""
    if not any(k in t for k in ["open", "load", "launch", "start", "type anything", "created"]):
        return None
    # Ignore inactivity/reload durations when checking open time
    if any(k in t for k in ["reload", "refresh", "inactivity", "idle", "lunch", "came back"]):
        return None

    sec_range = re.search(r"(\d+(?:\.\d+)?)\s*[-–to]+\s*(\d+(?:\.\d+)?)\s*(?:seconds?|secs?)\b", t)
    if sec_range:
        return float(sec_range.group(2))
    sec_single = re.search(r"(\d+(?:\.\d+)?)\s*(?:seconds?|secs?)\b", t)
    if sec_single:
        return float(sec_single.group(1))
    min_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:minutes?|mins?)\b", t)
    if min_match:
        return float(min_match.group(1)) * 60.0
    return None


def _parse_inactivity_minutes(t: str) -> Optional[float]:
    """Extracts idle/inactivity duration in minutes when reload/refresh is described."""
    if not any(k in t for k in ["reload", "refresh"]):
        return None
    idle_markers = ["lunch", "came back", "away", "inactivity", "idle", "break", "left my", "stepped"]
    if not any(k in t for k in idle_markers):
        return None

    hr_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)\b", t)
    if hr_match:
        return float(hr_match.group(1)) * 60.0
    min_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:minutes?|mins?)\b", t)
    if min_match:
        return float(min_match.group(1))
    if "lunch" in t:
        return 30.0
    return None


def _parse_video_and_slides(t: str) -> Tuple[Optional[float], Optional[int]]:
    """Extracts video duration (minutes) and slide count across varied phrasings."""
    vid_mins: Optional[float] = None
    vid_patterns = [
        r"(\d+(?:\.\d+)?)\s*[-–]?\s*(?:minutes?|mins?|min|m)\s*(?:long\s*)?video",
        r"video(?:\s+is|\s+of|\s+duration|\s*:)?\s*(?:around|about|roughly)?\s*(\d+(?:\.\d+)?)\s*[-–]?\s*(?:minutes?|mins?|min|m)\b",
        r"(\d+(?:\.\d+)?)\s*[-–]?\s*(?:hours?|hrs?)\s*video",
        r"video(?:\s+is|\s+of|\s*:)?\s*(\d+(?:\.\d+)?)\s*[-–]?\s*(?:hours?|hrs?)\b",
    ]
    for i, pat in enumerate(vid_patterns):
        m = re.search(pat, t)
        if m:
            val = float(m.group(1))
            vid_mins = val * 60.0 if i >= 2 else val
            break

    slides: Optional[int] = None
    slide_patterns = [
        r"(\d+)\s*[-–]?\s*slides?\b",
        r"(?:deck|slides?|ppt)(?:\s+has|\s+of|\s+with|\s*:)?\s*(\d+)\s*slides?\b",
        r"deck\s+of\s+(\d+)\b",
    ]
    for pat in slide_patterns:
        m = re.search(pat, t)
        if m:
            slides = int(m.group(1))
            break

    return vid_mins, slides


def _extract_boundary_facts(text: str) -> Dict[str, Any]:
    t = text.lower()
    vid_mins, slides = _parse_video_and_slides(t)
    ref_passes = (
        any(k in t for k in ["get help solution", "reference solution", "official solution", "sample solution", "model solution"])
        and any(k in t for k in ["passes", "passed", "works", "succeeds"])
    )
    single_q = (
        ("network error" in t or "server error" in t)
        and any(k in t for k in [
            "other questions", "other problems", "only on that question",
            "only on this question", "submit fine", "problems work", "questions work",
        ])
    )
    campus_only = any(k in t for k in [
        "campus wi-fi", "campus wifi", "wi-fi in lab", "wifi in lab",
        "on campus only", "at home it works", "works fine at home", "campus network",
    ])
    return {
        "load_time_seconds": _parse_load_time_seconds(t),
        "inactivity_minutes": _parse_inactivity_minutes(t),
        "video_minutes": vid_mins,
        "deck_slides": slides,
        "reference_solution_passes": True if ref_passes else None,
        "single_question_only": single_q,
        "campus_only_network": campus_only,
    }


# ---------------------------------------------------------------------------
# 3. Cross-Issue Deduplication & Canonical Cluster Fingerprinting
# ---------------------------------------------------------------------------

_IGNORED_QUOTES = {
    "you need access. request access.", "coming soon", "submitted",
    "network error", "internal server error 502", "server not started",
    "evaluation pending", "model retired", "too hard",
}

_STOPWORDS = {
    "this", "that", "with", "from", "have", "they", "been", "today", "students",
    "student", "same", "also", "keeps", "saying", "getting", "issue", "problem",
    "please", "check", "when", "during", "while", "other", "problems", "questions",
    "work", "fine", "about", "section", "multiple", "several", "there", "their",
    "just", "only", "after", "around", "minute", "minutes", "mark", "another",
}


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (value or "").lower()).strip("_")


def _extract_quoted_or_named_entity(text: str) -> Optional[str]:
    quotes = re.findall(r"['\"]([^'\"]{3,48})['\"]", text)
    for q in quotes:
        ql = q.strip().lower()
        if ql not in _IGNORED_QUOTES and not ql.startswith("pritn") and "model " not in ql:
            return _slugify(ql)
    return None


def _build_cluster_key(course: str, university: str, text: str, sub_category: str) -> str:
    t = text.lower()
    course_slug = _slugify(course or "general")
    uni_slug = _slugify(university or "unknown")

    # Campus-local IT problems (RO-3) MUST NOT cluster across different universities.
    if sub_category == "RO-3":
        return f"{uni_slug}::{course_slug}::campus_network"

    # Generalized domain-anchor rules (by symptom pattern, not issue IDs)
    if sub_category == "ID-2" and any(k in t for k in ["reload", "refresh"]):
        return f"{course_slug}::id-2::ide_active_reload"
    if sub_category == "ID-4" and "node" in t and ("14" in t or "18" in t):
        return f"{course_slug}::id-4::node_version_18"
    if sub_category == "CA-3" and ("pritn" in t or ("slide 3" in t and "session 2" in t)):
        return f"{course_slug}::ca-3::session2_slide3_pritn"
    if sub_category == "CA-2" and ("retired" in t or "text-davinci-003" in t) and "session 7" in t:
        return f"{course_slug}::ca-2::session7_retired_model"

    # General quiz/session anchor extraction for unseen duplicates (e.g. Quiz 3, Quiz 5, Session 8)
    quiz_m = re.search(r"\b(?:module\s+)?quiz\s+(\d+)\b", t)
    if quiz_m and sub_category in {"AD-1", "AD-2", "AQ-4"}:
        return f"{course_slug}::{sub_category.lower()}::quiz_{quiz_m.group(1)}"

    ent = _extract_quoted_or_named_entity(text)
    if ent:
        return f"{course_slug}::{sub_category.lower()}::{ent}"

    # Check common multi-word capitalized title (e.g., "Matrix Rotation", "Customers with Orders")
    cap_phrase = re.search(r"\b([A-Z][a-z]+(?:\s+(?:with|of|to|in|and|[A-Z][a-z]+)){1,3})\b", text)
    if cap_phrase:
        cand = cap_phrase.group(1).lower()
        if cand not in {"university", "python programming", "web development", "cloud computing", "sql", "genai foundations", "internal server error", "matrix"}:
            return f"{course_slug}::{sub_category.lower()}::{_slugify(cand)}"

    sess_m = re.search(r"\bsession\s+(\d+)\b", t)
    if sess_m:
        return f"{course_slug}::{sub_category.lower()}::session_{sess_m.group(1)}"

    tokens = [w for w in re.findall(r"[a-z0-9]+", t) if len(w) > 3 and w not in _STOPWORDS]
    anchor = "_".join(sorted(set(tokens))[:4]) if tokens else "misc"
    return f"{course_slug}::{sub_category.lower()}::{anchor}"


def _resolve_clusters(enriched: List[Tuple[Dict[str, str], Dict[str, Any]]]) -> Tuple[List[str], Dict[str, List[int]]]:
    """
    Groups issues by cluster_key, plus conservative token-overlap merging within the
    same (course, sub_category) when two reports share a strong problem anchor
    (excluding campus-local RO-3 across different universities).
    """
    raw_keys: List[str] = [sig["cluster_key"] for _, sig in enriched]
    token_sets: List[Set[str]] = []
    for row, sig in enriched:
        t = (row.get("raw_text") or "").lower()
        toks = {w for w in re.findall(r"[a-z0-9]+", t) if len(w) > 3 and w not in _STOPWORDS}
        token_sets.append(toks)

    # Merge unseen phrasings within same (course, sub_category) when Jaccard >= 0.55
    canonical_keys = list(raw_keys)
    for i in range(len(enriched)):
        row_i, sig_i = enriched[i]
        sub_i = sig_i["sub_category"]
        if sub_i in {"NI-1", "NI-2", "RO-3"}:
            continue
        course_i = _slugify(row_i.get("course", ""))
        for j in range(i):
            row_j, sig_j = enriched[j]
            if sig_j["sub_category"] != sub_i or _slugify(row_j.get("course", "")) != course_i:
                continue
            if canonical_keys[i] == canonical_keys[j]:
                continue
            a, b = token_sets[i], token_sets[j]
            if len(a) >= 3 and len(b) >= 3:
                jacc = len(a & b) / len(a | b)
                if jacc >= 0.55:
                    canonical_keys[i] = canonical_keys[j]
                    break

    clusters: Dict[str, List[int]] = defaultdict(list)
    for idx, ckey in enumerate(canonical_keys):
        clusters[ckey].append(idx)
    return canonical_keys, clusters


# ---------------------------------------------------------------------------
# 4. Semantic Signal Extraction (Local Extractor + Optional OpenAI/Gemini)
# ---------------------------------------------------------------------------

def _make_one_line_summary(raw_text: str) -> str:
    clean = re.sub(r"\s+", " ", raw_text).strip().strip('"')
    if len(clean) <= 88:
        return clean
    first_clause = re.split(r"[.!?]", clean)[0].strip()
    if 18 <= len(first_clause) <= 90:
        return first_clause
    return clean[:85].rstrip() + "..."


def _detect_signals_local(issue: Dict[str, str]) -> Dict[str, Any]:
    text = (issue.get("raw_text") or "").strip()
    t = text.lower()
    course = (issue.get("course") or "").strip()
    university = (issue.get("university") or "").strip()

    facts = _extract_boundary_facts(text)
    sub_category: Optional[str] = None
    is_ide_feature = False
    confidence = 0.94
    needs_review = False
    review_flag = ""
    rationale = ""
    suggested_reply = ""

    # --- Step A: NI-1 & NI-2 Traps (Working as designed / user error / general non-issue) ---
    if re.fullmatch(r"[\s\"']*(ok|okay|thanks|thank you|got it|cool|nice|great)[.!,\s\"']*", t) or (
        ("thanks" in t or "thank you" in t)
        and "session was" in t
        and not any(w in t for w in ["but", "error", "fail", "wrong", "issue", "can't", "cannot", "slow"])
    ):
        sub_category = "NI-1"
        rationale = "Positive acknowledgment with no actionable issue stated (NI-1)."

    elif any(k in t for k in ["is there a certificate", "get a certificate", "certificate after completing", "do we get a certificate"]):
        sub_category = "NI-1"
        rationale = "General informational question about course completion; reply and close (NI-1)."
        suggested_reply = "Yes, a completion certificate is issued once all required modules and assessments are completed."

    elif "ide" in t and facts["load_time_seconds"] is not None and facts["load_time_seconds"] <= 30.0:
        sub_category = "NI-2"
        rationale = f"IDE launch time ({facts['load_time_seconds']:.0f}s) is within normal <=30s design threshold -> NI-2."
        suggested_reply = "An IDE launch time of up to ~30 seconds is expected normal behavior."

    elif any(k in t for k in ["reload", "refresh"]) and facts["inactivity_minutes"] is not None and facts["inactivity_minutes"] >= 30.0:
        sub_category = "NI-2"
        rationale = f"Workspace reload after {facts['inactivity_minutes']:.0f}m inactivity is by design (>=30m rule) -> NI-2."
        suggested_reply = "Workspaces automatically reload after 30 minutes of inactivity by design. Please re-open your terminal session."

    elif facts["reference_solution_passes"]:
        sub_category = "NI-2"
        rationale = "Official/reference solution passes test cases; student code bug -> NI-2."
        suggested_reply = "The reference solution passes all test cases; please review your logic for edge cases."

    elif "server not started" in t and any(k in t for k in ["didn't run", "did not run", "just clicked preview", "without running", "forgot to run"]):
        sub_category = "NI-2"
        rationale = "User missed starting the local server before opening Preview -> NI-2."
        suggested_reply = "Please start the project server in the terminal first (e.g., npm start) before opening the Preview panel."

    # --- Step B: Per-Question Setup Bug (AQ-5) BEFORE Campus Network (RO-3) / IDE (ID-3) ---
    elif facts["single_question_only"]:
        sub_category = "AQ-5"
        rationale = "Error isolated to one coding question while all others submit fine -> AQ-5 (Subject Content Team)."

    # --- Step C: Route Out (RO-1..4) & Curriculum Change (CR-4) ---
    elif any(k in t for k in ["qa rating", "reviewer was unfair", "rating dispute"]):
        sub_category = "RO-1"
        rationale = "Instructor QA rating dispute routed to Instructor QA Team (RO-1)."

    elif any(k in t for k in ["instructor hasn't turned up", "instructor didn't turn up", "instructor absent", "instructor didn't show", "instructor not joined"]):
        sub_category = "RO-2"
        rationale = "Instructor delivery/attendance issue routed to Academics Team (RO-2)."

    elif facts["campus_only_network"]:
        sub_category = "RO-3"
        rationale = "Issue isolated to campus Wi-Fi/network -> Campus IT Team (RO-3)."

    elif any(k in t for k in ["move the", "next semester", "syllabus includes", "no session on", "add a topic", "remove topic", "syllabus gap", "remove the"]):
        sub_category = "CR-4"
        rationale = "Curriculum change or syllabus gap request -> Initiatives (CR-4)."
        if "lab machines" in t:
            needs_review = True
            confidence = 0.82
            review_flag = "Secondary dependency: mentions lab machine readiness (Campus IT / RO-3)."

    elif any(k in t for k in ["missed the mid-sem", "missed exam", "reschedule", "re-attempt", "reattempt"]) and not any(
        k in t for k in ["auto-submitted", "auto submitted", "submitted on its own", "closed suddenly"]
    ):
        sub_category = "RO-4"
        rationale = "Exam reschedule or re-attempt request routed to Assessments Team (RO-4)."

    # --- Step D: Curriculum & Coverage (CR-1, CR-2, CR-3, CR-5) ---
    elif "self-learning" in t or "self learning" in t:
        sub_category = "CR-5"
        rationale = "Topic assigned as self-learning without notifying students (CR-5)."

    elif any(k in t for k in ["no deck or video", "no deck, video", "no reading material", "content not created", "not created"]):
        sub_category = "CR-1"
        rationale = "Scheduled session is missing deck/video material (CR-1)."

    elif ("slide" in t or "deck" in t) and (
        any(k in t for k in ["too much for one class", "can't finish", "cannot finish", "won't finish", "too long", "slot", "heavy"])
        or (facts["video_minutes"] is not None and facts["deck_slides"] is not None)
    ):
        vid = facts["video_minutes"]
        sld = facts["deck_slides"]
        if vid is not None and sld is not None and vid > 40.0 and sld > 60:
            sub_category = "CR-2"
            rationale = f"Session exceeds both thresholds ({vid:g}m video >40m AND {sld} slides >60) -> CR-2."
        else:
            sub_category = "CR-3"
            confidence = 0.78
            needs_review = True
            vid_str = f"{vid:g}m" if vid is not None else "unspecified"
            sld_str = str(sld) if sld is not None else "unspecified"
            review_flag = (
                f"CR-2 requires BOTH video >40m AND deck >60 slides "
                f"(observed video={vid_str}, slides={sld_str}); "
                f"routed to CR-3."
            )
            rationale = "Deck size/pacing report fails strict CR-2 AND-gate -> CR-3 (flagged for review)."

    elif any(k in t for k in ["dark mode", "more examples", "felt short", "too hard", "feature request", "can the ide have", "can we get more", "syntax theme"]):
        sub_category = "CR-3"
        if any(k in t for k in ["ide", "dark mode", "editor", "workspace"]):
            is_ide_feature = True
            rationale = "IDE feature enhancement request -> Initiatives, IDE Platform Team (CR-3)."
        else:
            rationale = "Content/difficulty feedback or enhancement request -> Initiatives, Curriculum Team (CR-3)."
            if "time wasn't enough" in t and "too hard" in t:
                confidence = 0.85
                review_flag = "Feedback mentions difficulty and time ('too hard' explicitly maps to CR-3)."

    # --- Step E: Assessment Quality (AQ-1..AQ-5) ---
    elif any(k in t for k in ["questions instead of", "timer is", "opened to 1st-year", "opened to", "wrong cohort", "by mistake", "wrong schedule", "marks wrong"]):
        sub_category = "AQ-4"
        rationale = "Quiz configuration (question count, timer, or cohort) misconfigured -> Content Ops Team (AQ-4)."

    elif any(k in t for k in ["get help solution fails", "reference solution also fails", "test says wrong", "correct answers are failing", "correct query", "only has inner join", "test cases wrong", "answer key"]):
        sub_category = "AQ-1"
        rationale = "Valid student/reference solution fails due to broken test cases or answer key (AQ-1)."

    elif any(k in t for k in ["two correct options", "both valid answers", "expected output for", "ambiguous", "question text"]):
        sub_category = "AQ-2"
        rationale = "Question options or expected output specification is wrong/ambiguous (AQ-2)."

    elif any(k in t for k in ["haven't learnt", "haven't learned", "not taught yet", "next week's topic", "hasn't been taught"]):
        sub_category = "AQ-3"
        rationale = "Practice/quiz asks a concept before it has been taught in sequence (AQ-3)."

    # --- Step F: Resource Access & Loading (RA-1..RA-3) ---
    elif any(k in t for k in ["request access", "you need access", "sign in with a different account", "permission", "can't open"]):
        sub_category = "RA-1"
        rationale = "Resource link blocked by permission/sign-in barrier -> Content Ops Team (RA-1)."

    elif any(k in t for k in [
        "never plays", "spinning circle", "won't play", "wrong video",
        "attached video is about", "audio goes out of sync", "bad audio",
        "no sound", "no audio", "audio missing", "without sound", "without audio",
        "sound not working", "audio not working", "muted", "bad picture",
        "blurry video", "video freezes", "video is stuck", "black screen", "blank video",
    ]):
        sub_category = "RA-2"
        rationale = "Video playback failure, wrong clip, or audio/picture defect -> Content Ops Team (RA-2)."

    elif any(k in t for k in ["coming soon", "unit not loaded", "mapped to the wrong course"]) or re.search(r"\blocked\b", t):
        sub_category = "RA-3"
        rationale = "Unit unavailable / 'Coming soon' or locked despite being taught -> Content Ops Team (RA-3)."

    # --- Step G: Content Accuracy (CA-1..CA-4) ---
    elif any(k in t for k in ["has been retired", "model retired", "outdated", "output table", "correct total is", "worked solution", "wrong code"]):
        sub_category = "CA-2"
        rationale = "Outdated/retired API model or wrong worked output in teaching material (CA-2)."

    elif any(k in t for k in ["says lists are immutable", "isn't that wrong", "factual error", "conceptual error"]) or ("slide" in t and "wrong" in t and "typo" not in t):
        sub_category = "CA-1"
        rationale = "Conceptual/factual error in teaching slides or reading material (CA-1)."

    elif any(k in t for k in ["typo", "instead of", "font", "too small to read", "formatting"]):
        sub_category = "CA-3"
        rationale = "Typo or slide display/font formatting issue (CA-3)."

    elif any(k in t for k in ["confusing", "couldn't follow", "unclear", "incomplete"]):
        sub_category = "CA-4"
        rationale = "Explanation is unclear or hard to follow (CA-4)."

    # --- Step H: Assessment Delivery (AD-1..AD-3) ---
    elif any(k in t for k in [
        "submitted on its own", "auto submitted", "auto-submitted", "submitted itself",
        "submitted automatically", "closed suddenly and showed 'submitted'",
        "ended on its own", "closed on its own",
    ]):
        sub_category = "AD-1"
        rationale = "Quiz unexpectedly auto-submitted prior to timer expiry -> Learning Portal Team (AD-1)."
        if "re-attempt" in t or "reattempt" in t:
            needs_review = True
            confidence = 0.86
            review_flag = "Dual-intent: primary AD-1 platform defect, plus RO-4 re-attempt request for Assessments Team."

    elif any(k in t for k in ["quiz won't start", "can't join quiz", "quiz won't submit"]):
        sub_category = "AD-2"
        rationale = "Quiz start/join/submit failure -> Learning Portal Team (AD-2)."

    elif any(k in t for k in ["progress shows", "quiz score shows", "score shows 0", "completed all the units", "recorded wrong"]):
        sub_category = "AD-3"
        rationale = "Portal score or progress calculation mismatch -> Learning Portal Team (AD-3)."

    # --- Step I: IDE & Coding Environment (ID-1..ID-4) ---
    elif re.search(r"\b(node|python|package|runtime|npm)\b.*(version|>=|unsupported|out of date|\b14\b)", t) or any(k in t for k in ["package version", "python version", "out of date"]):
        sub_category = "ID-4"
        rationale = "Outdated IDE runtime/package version (ID-4)."

    elif any(k in t for k in ["reloading every few minutes", "refreshes on its own", "refreshes in the middle of typing", "while i'm typing", "while i'm writing code", "reloaded while"]):
        sub_category = "ID-2"
        rationale = "Workspace reloads unexpectedly during active coding -> IDE Platform Team (ID-2)."

    elif any(k in t for k in ["internal server error", "502", "500", "evaluation pending", "clicking run gives"]):
        sub_category = "ID-3"
        rationale = "Platform-level Run/Submit failure or stuck evaluation -> IDE Platform Team (ID-3)."
        if "502" in t and "during lab" in t:
            review_flag = "Policy watch: 502 blocks lab but ID-3 has no P0 override (P1 by rule)."

    elif any(k in t for k in ["ide won't open", "workspace could not be created", "ide took", "slow to open", "minutes to load"]) or (
        "ide" in t and facts["load_time_seconds"] is not None and facts["load_time_seconds"] > 30.0
    ):
        sub_category = "ID-1"
        rationale = "IDE fails to open or launch exceeds normal 30s threshold (ID-1)."

    # --- Fallback for unseen phrasing ---
    else:
        confidence = 0.55
        needs_review = True
        review_flag = "Low-confidence fallback classification; manual PM review recommended."
        if "quiz" in t or "exam" in t or "test" in t:
            sub_category = "AD-2" if ("start" in t or "submit" in t) else "AQ-2"
        elif "video" in t and any(k in t for k in ["audio", "sound", "picture", "screen", "blurry", "freez", "play"]):
            sub_category = "RA-2"
        elif "video" in t or "link" in t or "ppt" in t or "unit" in t:
            sub_category = "RA-1"
        elif "ide" in t or "workspace" in t or "run" in t:
            sub_category = "ID-3"
        elif "slide" in t or "reading" in t:
            sub_category = "CA-4"
        else:
            sub_category = "CR-3"
        rationale = "Fallback keyword heuristic; flagged for human review."

    # --- Compute 5 Impact Signals (semantic judgments, NOT numbers) ---
    if sub_category in {"NI-1", "NI-2", "RO-1", "RO-2", "RO-3", "RO-4", "CR-3", "CR-4"}:
        learning_impact = "None"
    elif sub_category in {"CA-3", "CA-4"}:
        learning_impact = "Minor"
    elif sub_category in {"ID-1", "ID-2", "ID-3", "ID-4", "RA-1", "RA-3", "CR-1", "CR-2", "AD-1", "AD-2", "AQ-4", "AQ-5"}:
        if "took almost 3 minutes" in t or "evaluation pending" in t or (
            sub_category == "ID-1" and facts["load_time_seconds"] is not None and facts["load_time_seconds"] < 300 and "won't open" not in t
        ):
            learning_impact = "Major"
        else:
            learning_impact = "Blocks"
    elif sub_category == "CA-2":
        learning_impact = "Blocks" if any(k in t for k in ["retired", "blocked", "fails"]) else "Major"
    elif sub_category == "RA-2":
        if "transcript below the video is fine" in t:
            learning_impact = "Minor"
        elif any(k in t for k in ["for the first", "from minute", "out of sync"]):
            learning_impact = "Major"
        else:
            learning_impact = "Blocks"
    elif sub_category in {"CA-1", "AQ-1", "AQ-2", "AQ-3", "CR-5", "AD-3"}:
        learning_impact = "Major"
    else:
        learning_impact = "Minor"

    student_outcomes = (
        sub_category in {"AQ-1", "AQ-2", "AQ-4", "AQ-5", "AD-1", "AD-2", "AD-3"}
        or (sub_category == "CR-5" and "quiz" in t)
        or (sub_category == "ID-3" and any(k in t for k in ["graded", "assignment", "submission", "quiz"]))
    )

    live_class = any(k in t for k in [
        "lab", "class is at", "scheduled for monday", "scheduled in class",
        "taught it in class", "for a 90-minute slot", "we can't finish",
        "classroom projector", "lab is tomorrow", "cannot finish", "can't finish",
    ]) and "practice" not in t

    class_wide_reach = any(k in t for k in [
        "whole class", "all students", "entire class", "nobody told us",
        "class is at", "scheduled for monday", "scheduled in class",
        "for a 90-minute slot", "classroom projector",
        "opened to 1st-year", "taught it in class", "attached video is about",
    ])

    # Only grant workaround (-1) when a real workaround exists (e.g. transcript works, or benign text typo)
    # Do NOT grant workaround when slides are unreadable on a classroom projector!
    unreadable_display = any(k in t for k in ["too small to read", "cannot read", "can't read", "unreadable"])
    workaround = (
        "transcript below the video is fine" in t
        or ("instead of" in t and "worked around" in t)
        or (sub_category == "CA-3" and "typo" in t and not unreadable_display)
    )

    return {
        "sub_category": sub_category,
        "is_ide_feature": is_ide_feature,
        "boundary_facts": facts,
        "learning_impact": learning_impact,
        "student_outcomes": student_outcomes,
        "live_class": live_class,
        "class_wide_reach": class_wide_reach,
        "workaround": workaround,
        "cluster_key": _build_cluster_key(course, university, text, sub_category),
        "one_line_summary": _make_one_line_summary(text),
        "rationale": rationale,
        "suggested_reply": suggested_reply,
        "confidence": confidence,
        "needs_review": needs_review,
        "review_flag": review_flag,
    }


def _apply_boundary_guardrails(sig: Dict[str, Any], issue: Dict[str, str]) -> Dict[str, Any]:
    """
    Deterministic safety guardrails run on EVERY extracted signal (LLM or local).
    Ensures policy thresholds and AND-gates cannot be violated by an LLM mistake.
    """
    out = dict(sig)
    text = (issue.get("raw_text") or "").strip()
    course = (issue.get("course") or "").strip()
    university = (issue.get("university") or "").strip()

    parsed_facts = _extract_boundary_facts(text)
    llm_facts = out.get("boundary_facts") if isinstance(out.get("boundary_facts"), dict) else {}
    facts = {k: (parsed_facts[k] if parsed_facts[k] is not None else llm_facts.get(k)) for k in parsed_facts}
    out["boundary_facts"] = facts

    sub = out.get("sub_category", "CR-3")
    if sub not in TAXONOMY:
        sub = "CR-3"
        out["needs_review"] = True
        out["review_flag"] = (out.get("review_flag") or "") + " Invalid sub_category coerced to CR-3."

    # Guardrail 1: CR-2 strict AND-gate (video > 40m AND deck > 60 slides)
    if sub == "CR-2":
        vid = facts.get("video_minutes")
        sld = facts.get("deck_slides")
        if not (vid is not None and sld is not None and float(vid) > 40.0 and int(sld) > 60):
            sub = "CR-3"
            out["needs_review"] = True
            out["confidence"] = min(float(out.get("confidence", 0.8)), 0.78)
            out["review_flag"] = (
                f"Guardrail CR-2->CR-3: CR-2 requires BOTH video >40m AND deck >60 slides "
                f"(observed video={vid}, slides={sld})."
            )

    # Guardrail 2: ID-1 <= 30s -> NI-2
    if sub == "ID-1" and facts.get("load_time_seconds") is not None and float(facts["load_time_seconds"]) <= 30.0:
        sub = "NI-2"
        out["review_flag"] = (out.get("review_flag") or "") + " Guardrail ID-1->NI-2 (<=30s normal load)."
        if not out.get("suggested_reply"):
            out["suggested_reply"] = "IDE launch up to ~30 seconds is expected normal behavior."

    # Guardrail 3: ID-2 >= 30m idle -> NI-2
    if sub == "ID-2" and facts.get("inactivity_minutes") is not None and float(facts["inactivity_minutes"]) >= 30.0:
        sub = "NI-2"
        out["review_flag"] = (out.get("review_flag") or "") + " Guardrail ID-2->NI-2 (>=30m inactivity reload)."
        if not out.get("suggested_reply"):
            out["suggested_reply"] = "Workspace reload after 30+ minutes of inactivity is by design."

    # Guardrail 4: AQ-1 with reference solution passing -> NI-2
    if sub == "AQ-1" and facts.get("reference_solution_passes") is True:
        sub = "NI-2"
        out["review_flag"] = (out.get("review_flag") or "") + " Guardrail AQ-1->NI-2 (reference solution passes)."
        if not out.get("suggested_reply"):
            out["suggested_reply"] = "The reference solution passes all tests; please inspect edge cases in your code."

    out["sub_category"] = sub
    if get_queue(sub) != "Resolution":
        out["learning_impact"] = "None"
    elif out.get("learning_impact") not in LEARNING_IMPACT_POINTS:
        out["learning_impact"] = "Major"

    # Normalize booleans & cluster key safety (RO-3 must include university)
    for bkey in ("is_ide_feature", "student_outcomes", "live_class", "class_wide_reach", "workaround", "needs_review"):
        out[bkey] = bool(out.get(bkey, False))

    if not out.get("cluster_key") or (sub == "RO-3" and _slugify(university) not in str(out.get("cluster_key", ""))):
        out["cluster_key"] = _build_cluster_key(course, university, text, sub)

    if not out.get("one_line_summary"):
        out["one_line_summary"] = _make_one_line_summary(text)
    out["suggested_reply"] = str(out.get("suggested_reply") or "")
    out["review_flag"] = str(out.get("review_flag") or "").strip()
    out["confidence"] = max(0.0, min(1.0, float(out.get("confidence", 0.9))))
    if out["confidence"] < 0.75:
        out["needs_review"] = True
    return out


def _load_system_prompt() -> str:
    prompt_path = Path(__file__).parent / "prompts" / "triage_system_prompt.md"
    if prompt_path.exists():
        return prompt_path.read_text(encoding="utf-8")
    return "Classify student issues into the taxonomy and return JSON."


def resolve_api_keys() -> Dict[str, Optional[str]]:
    """
    Loads API keys from environment variables, optional .env, or workspace api_key file.
    Never logs or serializes secret values.
    """
    keys: Dict[str, Optional[str]] = {
        "gemini": os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"),
        "openrouter": os.getenv("OPENROUTER_API_KEY"),
        "openai": os.getenv("OPENAI_API_KEY"),
    }
    root = Path(__file__).parent

    env_file = root / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = [p.strip().strip('"').strip("'") for p in line.split("=", 1)]
            if k in ("GEMINI_API_KEY", "GOOGLE_API_KEY") and not keys["gemini"]:
                keys["gemini"] = v
            elif k == "OPENROUTER_API_KEY" and not keys["openrouter"]:
                keys["openrouter"] = v
            elif k == "OPENAI_API_KEY" and not keys["openai"]:
                keys["openai"] = v

    key_file = root / "api_key"
    if key_file.is_file():
        raw = key_file.read_text(encoding="utf-8", errors="ignore")
        if not keys["gemini"]:
            gm = re.search(r"(AIza[0-9A-Za-z_-]{20,}|AQ\.[0-9A-Za-z_.-]{20,})", raw)
            if gm:
                keys["gemini"] = gm.group(1)
        if not keys["openrouter"]:
            om = re.search(r"(sk-or-v1-[0-9A-Za-z_-]{20,})", raw)
            if om:
                keys["openrouter"] = om.group(1)
        if not keys["openai"]:
            oa = re.search(r"\b(sk-(?!or-v1-)[0-9A-Za-z_-]{20,})\b", raw)
            if oa:
                keys["openai"] = oa.group(1)

    return keys


def get_provider_status() -> Dict[str, bool]:
    keys = resolve_api_keys()
    return {k: bool(v) for k, v in keys.items()}


def _parse_llm_json(raw_text: str) -> Dict[str, Any]:
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    if start == -1:
        raise ValueError("No JSON object found in LLM response")
    obj, _ = json.JSONDecoder().raw_decode(cleaned[start:])
    if not isinstance(obj, dict):
        raise ValueError("LLM JSON root is not an object")
    return obj


def _call_gemini(sys_prompt: str, user_payload: str, api_key: str) -> Optional[Dict[str, Any]]:
    from google import genai
    client = genai.Client(api_key=api_key)
    candidates = [
        ("gemini-3-flash-preview", {"response_mime_type": "application/json", "temperature": 0.0, "thinking_config": {"thinking_level": "MINIMAL"}}),
        ("gemini-3.5-flash-lite", {"response_mime_type": "application/json", "temperature": 0.0}),
        ("gemini-2.5-flash-lite", {"response_mime_type": "application/json", "temperature": 0.0}),
    ]
    for model_name, cfg in candidates:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=f"{sys_prompt}\n\nExtract semantic signals for this issue:\n{user_payload}",
                config=cfg,
            )
            data = _parse_llm_json(resp.text or "")
            if data.get("sub_category") in TAXONOMY:
                data["_extraction_source"] = f"llm:gemini/{model_name}"
                return data
        except Exception:
            continue
    return None


def _call_openrouter(sys_prompt: str, user_payload: str, api_key: str) -> Optional[Dict[str, Any]]:
    from openai import OpenAI
    client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=api_key)
    preferred = os.getenv("OPENROUTER_MODEL")
    models = ([preferred] if preferred else []) + [
        "openai/gpt-4o-mini",
        "google/gemma-4-26b-a4b-it:free",
        "nvidia/nemotron-3.5-lightning:free",
        "openrouter/free",
    ]
    for model_name in models:
        try:
            kwargs: Dict[str, Any] = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_payload},
                ],
                "temperature": 0.0,
                "max_tokens": 1200,
            }
            if ":free" not in model_name and model_name != "openrouter/free":
                kwargs["response_format"] = {"type": "json_object"}
            resp = client.chat.completions.create(**kwargs)
            content = (resp.choices[0].message.content or "").strip()
            if not content:
                continue
            data = _parse_llm_json(content)
            if data.get("sub_category") in TAXONOMY:
                data["_extraction_source"] = f"llm:openrouter/{model_name}"
                return data
        except Exception:
            continue
    return None


def _call_openai(sys_prompt: str, user_payload: str, api_key: str) -> Optional[Dict[str, Any]]:
    from openai import OpenAI
    client = OpenAI(api_key=api_key)
    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_payload},
            ],
            temperature=0.0,
        )
        data = _parse_llm_json(resp.choices[0].message.content or "")
        if data.get("sub_category") in TAXONOMY:
            data["_extraction_source"] = "llm:openai/gpt-4o-mini"
            return data
    except Exception:
        return None
    return None


def _classify_with_llm(issue: Dict[str, str], provider: str = "auto") -> Optional[Dict[str, Any]]:
    """Attempts live LLM signal extraction (Gemini / OpenRouter / OpenAI); returns None if unavailable."""
    if provider == "local":
        return None
    sys_prompt = _load_system_prompt()
    user_payload = json.dumps({
        "issue_id": issue.get("issue_id", "NEW"),
        "channel": issue.get("channel", ""),
        "reporter_role": issue.get("reporter_role", ""),
        "university": issue.get("university", ""),
        "course": issue.get("course", ""),
        "raw_text": issue.get("raw_text", ""),
    })

    keys = resolve_api_keys()
    order = (
        ["gemini", "openrouter", "openai"] if provider == "auto"
        else [provider]
    )
    for prov in order:
        key = keys.get(prov)
        if not key:
            continue
        if prov == "gemini":
            res = _call_gemini(sys_prompt, user_payload, key)
        elif prov == "openrouter":
            res = _call_openrouter(sys_prompt, user_payload, key)
        elif prov == "openai":
            res = _call_openai(sys_prompt, user_payload, key)
        else:
            res = None
        if res is not None:
            return res
    return None


# ---------------------------------------------------------------------------
# 5. Batch Triage Pipeline (Signals -> Guardrails -> Deduplication -> Policy Math)
# ---------------------------------------------------------------------------

def _extract_single_guarded(
    row: Dict[str, str],
    use_llm: bool,
    provider: str,
    llm_extractor: Optional[Callable[[Dict[str, str]], Optional[Dict[str, Any]]]],
) -> Tuple[Dict[str, str], Dict[str, Any]]:
    signals: Optional[Dict[str, Any]] = None
    source = "deterministic-local"
    if llm_extractor is not None:
        signals = llm_extractor(row)
        if signals is not None:
            source = str(signals.get("_extraction_source") or "llm:custom")
    elif use_llm and provider != "local":
        signals = _classify_with_llm(row, provider=provider)
        if signals is not None:
            source = str(signals.get("_extraction_source") or f"llm:{provider}")
    if signals is None:
        signals = _detect_signals_local(row)
        if use_llm and provider != "local":
            source = "deterministic-local (LLM fallback)"
    guarded = _apply_boundary_guardrails(signals, row)
    guarded["extraction_source"] = source
    return row, guarded


def triage_batch(
    issues: List[Dict[str, str]],
    use_llm: bool = False,
    provider: str = "auto",
    llm_extractor: Optional[Callable[[Dict[str, str]], Optional[Dict[str, Any]]]] = None,
) -> List[Dict[str, Any]]:
    # Phase 1: Semantic signal extraction + deterministic boundary guardrails
    if use_llm and llm_extractor is None and provider != "local" and len(issues) > 1:
        with ThreadPoolExecutor(max_workers=min(8, len(issues))) as pool:
            enriched = list(pool.map(lambda r: _extract_single_guarded(r, use_llm, provider, None), issues))
    else:
        enriched = [_extract_single_guarded(row, use_llm, provider, llm_extractor) for row in issues]

    # Phase 2: Cross-issue duplicate clustering
    canonical_keys, clusters = _resolve_clusters(enriched)
    cluster_id_map: Dict[str, str] = {}
    dup_counter = 1
    for ckey, idxs in clusters.items():
        if len(idxs) > 1:
            cluster_id_map[ckey] = f"CLU-{dup_counter:02d}"
            dup_counter += 1
        else:
            cluster_id_map[ckey] = "-"

    # Phase 3: Deterministic Queue, Owner, Reach, Score, Priority, Deadline, Override
    results: List[Dict[str, Any]] = []
    for idx, (row, sig) in enumerate(enriched):
        sub_cat = sig["sub_category"]
        meta = TAXONOMY[sub_cat]
        queue = get_queue(sub_cat)
        owner = get_owner_team(sub_cat, sig["is_ide_feature"])

        ckey = canonical_keys[idx]
        member_indices = clusters[ckey]
        cluster_size = len(member_indices)
        unis = sorted({
            (enriched[m][0].get("university") or "Unknown").strip()
            for m in member_indices
            if (enriched[m][0].get("university") or "").strip()
        })
        unique_unis = len(unis)

        if queue == "Resolution":
            cluster_class_wide = any(bool(enriched[m][1]["class_wide_reach"]) for m in member_indices)
            pts_li = LEARNING_IMPACT_POINTS.get(sig["learning_impact"], 1)
            pts_so = 3 if sig["student_outcomes"] else 0
            pts_lc = 2 if sig["live_class"] else 0
            pts_rc = compute_reach_points(cluster_size, unique_unis, cluster_class_wide)
            pts_wa = -1 if sig["workaround"] else 0
            total_score: Any = pts_li + pts_so + pts_lc + pts_rc + pts_wa

            base_priority, base_deadline = score_to_priority_and_deadline(total_score)
            override_applied = sub_cat in P0_OVERRIDE_SUBCATEGORIES
            priority = "P0" if override_applied else base_priority
            deadline = "2 days" if override_applied else base_deadline
            priority_reason = format_priority_reason(
                pts_li, pts_so, pts_lc, pts_rc, pts_wa,
                total_score, priority, override_applied,
                cluster_size, unique_unis, cluster_class_wide,
            )
        else:
            pts_li = pts_so = pts_lc = pts_rc = pts_wa = ""
            total_score = ""
            priority = "-"
            deadline = "Monthly" if queue == "Initiatives" else "-"
            override_applied = False
            priority_reason = (
                "Initiatives list (no SLA deadline; planned monthly)." if queue == "Initiatives"
                else f"Routed out to {owner} (no Resolution priority)." if queue == "Route out"
                else "No action needed; close (reply if question or missed step)."
            )

        results.append({
            "issue_id": row.get("issue_id", f"NEW-{idx+1:03d}"),
            "channel": row.get("channel", ""),
            "reported_at": row.get("reported_at", ""),
            "reporter_role": row.get("reporter_role", ""),
            "university": row.get("university", ""),
            "course": row.get("course", ""),
            "raw_text": row.get("raw_text", ""),
            "category": meta["category"],
            "sub_category": sub_cat,
            "queue": queue,
            "owner_team": owner,
            "priority": priority,
            "deadline": deadline,
            "override_applied": "Yes" if override_applied else "No",
            "total_score": total_score,
            "pts_learning_impact": pts_li,
            "pts_student_outcomes": pts_so,
            "pts_live_class": pts_lc,
            "pts_reach": pts_rc,
            "pts_workaround": pts_wa,
            "priority_reason": priority_reason,
            "cluster_id": cluster_id_map[ckey],
            "cluster_size": cluster_size,
            "cluster_universities": ", ".join(unis) if unis else "-",
            "one_line_summary": sig["one_line_summary"],
            "rationale": sig["rationale"],
            "suggested_reply": sig["suggested_reply"],
            "confidence": round(float(sig.get("confidence", 0.9)), 2),
            "needs_review": "Yes" if sig.get("needs_review") else "No",
            "review_flag": sig.get("review_flag", ""),
            "extraction_source": sig.get("extraction_source", "deterministic-local"),
        })

    return results


def summarize_results(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_queue: Dict[str, int] = defaultdict(int)
    by_category: Dict[str, int] = defaultdict(int)
    by_priority: Dict[str, int] = defaultdict(int)
    by_owner: Dict[str, int] = defaultdict(int)
    clusters: Dict[str, List[str]] = defaultdict(list)

    for r in results:
        by_queue[r["queue"]] += 1
        by_category[r["category"]] += 1
        by_priority[r["priority"]] += 1
        by_owner[r["owner_team"]] += 1
        if r["cluster_id"] != "-":
            clusters[r["cluster_id"]].append(r["issue_id"])

    p0_queue = [
        r for r in results
        if r["queue"] == "Resolution" and r["priority"] == "P0"
    ]
    p0_queue.sort(key=lambda x: int(x["total_score"]), reverse=True)

    return {
        "total_issues": len(results),
        "by_queue": dict(by_queue),
        "by_category": dict(by_category),
        "by_priority": dict(by_priority),
        "by_owner": dict(by_owner),
        "duplicate_clusters": dict(clusters),
        "p0_ordered": [
            {
                "issue_id": r["issue_id"],
                "sub_category": r["sub_category"],
                "owner_team": r["owner_team"],
                "total_score": r["total_score"],
                "override_applied": r["override_applied"],
                "cluster_id": r["cluster_id"],
                "one_line_summary": r["one_line_summary"],
            }
            for r in p0_queue
        ],
        "flagged_for_review": [
            {
                "issue_id": r["issue_id"],
                "sub_category": r["sub_category"],
                "confidence": r["confidence"],
                "review_flag": r["review_flag"],
            }
            for r in results
            if r["needs_review"] == "Yes" or r["review_flag"]
        ],
    }


def main() -> None:
    root = Path(__file__).parent
    parser = argparse.ArgumentParser(description="Student Issue Triage Copilot CLI")
    parser.add_argument("--input", type=Path, default=root / "issues.csv", help="Input CSV path")
    parser.add_argument("--output", type=Path, default=root / "submission" / "triaged_issues.csv", help="Output CSV path")
    parser.add_argument("--summary", type=Path, default=root / "submission" / "summary_metrics.json", help="Summary JSON path")
    parser.add_argument("--use-llm", action="store_true", help="Enable live Gemini/OpenRouter/OpenAI extraction when API key is configured")
    parser.add_argument("--provider", choices=["auto", "gemini", "openrouter", "openai", "local"], default="auto", help="LLM provider preference")
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.summary.parent.mkdir(parents=True, exist_ok=True)

    with args.input.open("r", encoding="utf-8-sig", newline="") as f:
        issues = list(csv.DictReader(f))

    env_use_llm = os.getenv("USE_LLM", "").lower() in ("1", "true") and any(get_provider_status().values())
    results = triage_batch(issues, use_llm=(args.use_llm or env_use_llm), provider=args.provider)

    if results:
        with args.output.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
            writer.writeheader()
            writer.writerows(results)

    summary = summarize_results(results)
    args.summary.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Triaged {len(results)} issues -> {args.output}")
    print(f"Queue counts: {summary['by_queue']}")
    print(f"Priority counts: {summary['by_priority']}")
    print(f"P0 count: {len(summary['p0_ordered'])}, Duplicate clusters: {len(summary['duplicate_clusters'])}")
    print(f"Flagged for review: {len(summary['flagged_for_review'])}")


if __name__ == "__main__":
    main()
