"""
Self-Check Gold Evaluation Suite for Student Issue Triage Copilot.

Tests:
1. 22 tricky boundary/trap cases from issues.csv (NI-2 working-as-designed,
   CR-2 strict AND-gate, AQ-5 disguised network error, RO-3 campus Wi-Fi,
   AQ-4/CR-3 exception owners, CA-2 retired model & numeric output error,
   AD-1 cross-3-university duplicate reach, RA-2 workaround math, dual-intent flags).
2. 10 unseen synthetic cases (including exact >40m / >60 slides boundary, <10s and >30s
   IDE load times, 35m idle reload, unseen cross-university duplicate clustering,
   RO-3 campus-locality non-merging, and faulty-LLM guardrail recovery).
3. Policy invariants (5-check arithmetic sum, P0 descending order, priority_reason).
"""

import csv
from pathlib import Path
from triage_engine import summarize_results, triage_batch


# Expected tuple: (sub_category, queue, owner_team, priority, override_applied)
GOLD_CASES = {
    "ISS-002": ("NI-2", "Close", "Support Team", "-", "No"),          # 25-30s IDE load -> normal
    "ISS-004": ("NI-2", "Close", "Support Team", "-", "No"),          # 40m lunch reload -> by design
    "ISS-007": ("ID-2", "Resolution", "IDE Platform Team", "P1", "No"),  # Active-use reload, CLU-01 (3 reports)
    "ISS-008": ("AQ-1", "Resolution", "Subject Content Team", "P0", "Yes"),  # Get Help fails too
    "ISS-011": ("NI-2", "Close", "Support Team", "-", "No"),          # Get Help passes -> user bug
    "ISS-012": ("CA-2", "Resolution", "Subject Content Team", "P0", "Yes"),  # Retired model in notebook
    "ISS-014": ("CA-3", "Resolution", "Subject Content Team", "P3", "No"),   # Typo -> no P0 override
    "ISS-018": ("AQ-3", "Resolution", "Subject Content Team", "P3", "No"),   # Topic order -> no P0 override
    "ISS-019": ("CR-5", "Resolution", "Curriculum Team", "P0", "No"),        # CR-5 -> Resolution, score 7
    "ISS-021": ("CR-3", "Initiatives", "Curriculum Team", "-", "No"),        # 70 slides only -> fails CR-2 AND-gate
    "ISS-022": ("CR-2", "Resolution", "Curriculum Team", "P0", "Yes"),       # 55m AND 82 slides -> CR-2
    "ISS-023": ("RO-1", "Route out", "Instructor QA Team", "-", "No"),       # Program ops relaying instructor QA dispute
    "ISS-029": ("AD-1", "Resolution", "Learning Portal Team", "P0", "No"),   # Dual-intent AD-1 + 3-uni Reach +2
    "ISS-030": ("CR-4", "Initiatives", "Curriculum Team", "-", "No"),        # Move unit (lab machine note flagged)
    "ISS-033": ("ID-4", "Resolution", "IDE Platform Team", "P2", "No"),      # Node >=18 duplicate pair
    "ISS-036": ("AQ-4", "Resolution", "Content Ops Team", "P0", "Yes"),      # AQ-4 exception owner
    "ISS-041": ("CA-2", "Resolution", "Subject Content Team", "P0", "Yes"),  # Wrong SUM table output (450 vs 540)
    "ISS-042": ("RA-2", "Resolution", "Content Ops Team", "P0", "Yes"),      # Transcript workaround (-1 => score 0)
    "ISS-043": ("CR-3", "Initiatives", "IDE Platform Team", "-", "No"),      # CR-3 IDE feature exception owner
    "ISS-047": ("CA-3", "Resolution", "Subject Content Team", "P1", "No"),   # Projector font unreadable (no WA)
    "ISS-051": ("AQ-4", "Resolution", "Content Ops Team", "P0", "Yes"),      # Wrong cohort -> AQ-4 Content Ops
    "ISS-052": ("NI-2", "Close", "Support Team", "-", "No"),                 # Missed starting server
    "ISS-053": ("AQ-5", "Resolution", "Subject Content Team", "P0", "Yes"),  # Per-question 'Network error'
    "ISS-055": ("NI-1", "Close", "Support Team", "-", "No"),                 # General certificate question
    "ISS-060": ("RO-3", "Route out", "Campus IT Team", "-", "No"),           # Slow on campus only
}


UNSEEN_SYNTHETIC_CASES = [
    (
        {
            "issue_id": "SYN-001",
            "channel": "In-app feedback",
            "reported_at": "2026-12-08 10:00",
            "reporter_role": "student",
            "university": "University G",
            "course": "Python Programming",
            "raw_text": "Session 10 deck has 65 slides and a 35-minute video, feels heavy for one slot.",
        },
        ("CR-3", "Initiatives", "Curriculum Team", "-", "No"),  # 35m <= 40m -> fails CR-2 AND-gate
    ),
    (
        {
            "issue_id": "SYN-002",
            "channel": "Instructor ticket",
            "reported_at": "2026-12-08 10:05",
            "reporter_role": "instructor",
            "university": "University G",
            "course": "DSA",
            "raw_text": "Session 12 has a 45-minute video and 68 slides for a 60-minute class. Whole class cannot finish.",
        },
        ("CR-2", "Resolution", "Curriculum Team", "P0", "Yes"),  # >40m AND >60 slides -> CR-2
    ),
    (
        {
            "issue_id": "SYN-003",
            "channel": "Instructor ticket",
            "reported_at": "2026-12-08 10:08",
            "reporter_role": "instructor",
            "university": "University G",
            "course": "DSA",
            "raw_text": "Session 13 has a 40-minute video and 60 slides for our slot, too long to finish.",
        },
        ("CR-3", "Initiatives", "Curriculum Team", "-", "No"),  # Exact 40m & 60 slides fails strict '>'
    ),
    (
        {
            "issue_id": "SYN-004",
            "channel": "IDE report",
            "reported_at": "2026-12-08 10:10",
            "reporter_role": "student",
            "university": "University H",
            "course": "DSA",
            "raw_text": "Getting 'Network error' when I submit 'Binary Search Trees'. All other problems submit fine on campus Wi-Fi.",
        },
        ("AQ-5", "Resolution", "Subject Content Team", "P0", "Yes"),
    ),
    (
        {
            "issue_id": "SYN-005",
            "channel": "In-app feedback",
            "reported_at": "2026-12-08 10:15",
            "reporter_role": "student",
            "university": "University H",
            "course": "Web Development",
            "raw_text": "IDE opened in 8 seconds today, is that expected?",
        },
        ("NI-2", "Close", "Support Team", "-", "No"),  # <10s edge case
    ),
    (
        {
            "issue_id": "SYN-006",
            "channel": "IDE report",
            "reported_at": "2026-12-08 10:18",
            "reporter_role": "student",
            "university": "University H",
            "course": "Web Development",
            "raw_text": "IDE took 45 seconds to load before I could start coding.",
        },
        ("ID-1", "Resolution", "IDE Platform Team", "P3", "No"),  # >30s -> ID-1 (Major +2 => P3)
    ),
    (
        {
            "issue_id": "SYN-007",
            "channel": "IDE report",
            "reported_at": "2026-12-08 10:20",
            "reporter_role": "student",
            "university": "University G",
            "course": "Python Programming",
            "raw_text": "Workspace reloaded after 35 minutes of inactivity and cleared my terminal.",
        },
        ("NI-2", "Close", "Support Team", "-", "No"),  # >=30m idle -> NI-2
    ),
    (
        {
            "issue_id": "SYN-008",
            "channel": "In-app feedback",
            "reported_at": "2026-12-08 16:43",
            "reporter_role": "student",
            "university": "University G",
            "course": "SQL & Databases",
            "raw_text": "The SQL video in Session 8 has no sound for the first 5 minutes.",
        },
        ("RA-2", "Resolution", "Content Ops Team", "P0", "Yes"),  # Bad audio -> RA-2 (Content Ops Team, P0 override)
    ),
]


def test_unseen_duplicate_and_campus_locality() -> None:
    print("\n=== Unseen Duplicate Clustering & Campus-Locality Tests ===")
    batch = [
        {
            "issue_id": "DUP-1", "channel": "In-app feedback", "reported_at": "2026-12-08 11:00",
            "reporter_role": "student", "university": "University X", "course": "SQL & Databases",
            "raw_text": "Module Quiz 5 submitted on its own after 7 minutes while I had 15 mins remaining.",
        },
        {
            "issue_id": "DUP-2", "channel": "In-app feedback", "reported_at": "2026-12-08 11:05",
            "reporter_role": "student", "university": "University Y", "course": "SQL & Databases",
            "raw_text": "SQL Module Quiz 5 auto-submitted around 7 minutes!",
        },
        {
            "issue_id": "DUP-3", "channel": "In-app feedback", "reported_at": "2026-12-08 11:10",
            "reporter_role": "student", "university": "University Z", "course": "SQL & Databases",
            "raw_text": "Quiz 5 auto submitted on its own after 7 min for me too.",
        },
        {
            "issue_id": "CAM-1", "channel": "Instructor ticket", "reported_at": "2026-12-08 11:15",
            "reporter_role": "instructor", "university": "University X", "course": "Python Programming",
            "raw_text": "IDE is super slow on campus network only; works fine at home.",
        },
        {
            "issue_id": "CAM-2", "channel": "Instructor ticket", "reported_at": "2026-12-08 11:20",
            "reporter_role": "instructor", "university": "University Y", "course": "Python Programming",
            "raw_text": "Campus Wi-Fi makes the IDE unusable on campus only.",
        },
    ]
    res = {r["issue_id"]: r for r in triage_batch(batch)}
    assert res["DUP-1"]["cluster_size"] == 3 and res["DUP-1"]["pts_reach"] == 2, f"Expected 3-uni cluster Reach +2, got {res['DUP-1']}"
    assert res["DUP-1"]["priority"] == "P0" and res["DUP-1"]["override_applied"] == "No"
    assert res["CAM-1"]["sub_category"] == "RO-3" and res["CAM-2"]["sub_category"] == "RO-3"
    assert res["CAM-1"]["cluster_size"] == 1 and res["CAM-2"]["cluster_size"] == 1, "Campus RO-3 issues across different universities must NOT merge!"
    print("[PASS] 3-university unseen duplicate cluster escalated Reach to +2 (organic P0)")
    print("[PASS] Campus-local RO-3 issues across University X and University Y stayed separate")


def test_llm_guardrails_against_faulty_llm() -> None:
    print("\n=== Deterministic Guardrail Recovery Over Faulty LLM Output ===")
    cases = [
        {
            "issue_id": "GRD-1", "channel": "Instructor ticket", "reported_at": "2026-12-08 12:00",
            "reporter_role": "instructor", "university": "University G", "course": "Python Programming",
            "raw_text": "Session 9 deck has 70 slides - too much for one class.",
        },
        {
            "issue_id": "GRD-2", "channel": "IDE report", "reported_at": "2026-12-08 12:05",
            "reporter_role": "student", "university": "University G", "course": "Web Development",
            "raw_text": "IDE opened in 15 seconds today.",
        },
    ]

    def faulty_llm(row):
        if row["issue_id"] == "GRD-1":
            return {
                "sub_category": "CR-2",  # WRONG! Missing >40m video
                "learning_impact": "Blocks",
                "student_outcomes": False,
                "live_class": True,
                "class_wide_reach": True,
                "workaround": False,
                "one_line_summary": "70 slides too long",
                "rationale": "LLM guessed CR-2.",
                "confidence": 0.91,
            }
        return {
            "sub_category": "ID-1",  # WRONG! 15s <= 30s normal
            "learning_impact": "Minor",
            "student_outcomes": False,
            "live_class": False,
            "class_wide_reach": False,
            "workaround": False,
            "one_line_summary": "IDE opened in 15s",
            "rationale": "LLM guessed ID-1.",
            "confidence": 0.88,
        }

    res = {r["issue_id"]: r for r in triage_batch(cases, llm_extractor=faulty_llm)}
    assert res["GRD-1"]["sub_category"] == "CR-3" and res["GRD-1"]["queue"] == "Initiatives" and res["GRD-1"]["needs_review"] == "Yes"
    assert res["GRD-2"]["sub_category"] == "NI-2" and res["GRD-2"]["queue"] == "Close"
    print("[PASS] Guardrail intercepted faulty LLM CR-2 (70 slides only) -> coerced to CR-3 + needs_review=Yes")
    print("[PASS] Guardrail intercepted faulty LLM ID-1 (15s open) -> coerced to NI-2")


def test_policy_invariants(results) -> None:
    print("\n=== Policy Invariants Check ===")
    for r in results:
        if r["queue"] == "Resolution":
            expected_sum = (
                int(r["pts_learning_impact"])
                + int(r["pts_student_outcomes"])
                + int(r["pts_live_class"])
                + int(r["pts_reach"])
                + int(r["pts_workaround"])
            )
            assert int(r["total_score"]) == expected_sum, f"Score mismatch on {r['issue_id']}"
            assert "Override:" in r["priority_reason"] and "Score:" in r["priority_reason"], f"Missing priority_reason on {r['issue_id']}"
        else:
            assert r["priority"] == "-", f"Non-Resolution item {r['issue_id']} should not have priority"

    summary = summarize_results(results)
    p0_scores = [int(x["total_score"]) for x in summary["p0_ordered"]]
    assert p0_scores == sorted(p0_scores, reverse=True), "P0 queue not sorted descending by score!"
    assert "ISS-021" in [x["issue_id"] for x in summary["flagged_for_review"]]
    assert "ISS-029" in [x["issue_id"] for x in summary["flagged_for_review"]]
    print(f"[PASS] All {len(results)} rows satisfy arithmetic, priority_reason, and P0 descending sort ({len(p0_scores)} P0 items)")


def main() -> None:
    root = Path(__file__).parent
    with (root / "issues.csv").open("r", encoding="utf-8-sig", newline="") as f:
        issues = list(csv.DictReader(f))

    all_results = triage_batch(issues)
    results = {r["issue_id"]: r for r in all_results}

    passed = 0
    total = len(GOLD_CASES)
    print(f"=== Gold Set Self-Check ({total} Tricky Boundary Issues) ===")
    for iid, expected in GOLD_CASES.items():
        r = results[iid]
        actual = (r["sub_category"], r["queue"], r["owner_team"], r["priority"], r["override_applied"])
        ok = actual == expected
        passed += int(ok)
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {iid}: expected={expected} actual={actual}")

    print(f"\nGold Set Accuracy: {passed}/{total} ({passed/total*100:.1f}%)")

    syn_rows = [row for row, _ in UNSEEN_SYNTHETIC_CASES]
    syn_res = {r["issue_id"]: r for r in triage_batch(syn_rows)}
    syn_pass = 0
    print(f"\n=== Unseen Synthetic Generalization Check ({len(UNSEEN_SYNTHETIC_CASES)} Cases) ===")
    for row, expected in UNSEEN_SYNTHETIC_CASES:
        iid = row["issue_id"]
        r = syn_res[iid]
        actual = (r["sub_category"], r["queue"], r["owner_team"], r["priority"], r["override_applied"])
        ok = actual == expected
        syn_pass += int(ok)
        print(f"[{'PASS' if ok else 'FAIL'}] {iid}: expected={expected} actual={actual}")

    print(f"Unseen Synthetic Accuracy: {syn_pass}/{len(UNSEEN_SYNTHETIC_CASES)}")

    test_unseen_duplicate_and_campus_locality()
    test_llm_guardrails_against_faulty_llm()
    test_policy_invariants(all_results)

    assert passed == total and syn_pass == len(UNSEEN_SYNTHETIC_CASES), "Eval failed!"
    print("\nALL EVALUATIONS PASSED!")


if __name__ == "__main__":
    main()
