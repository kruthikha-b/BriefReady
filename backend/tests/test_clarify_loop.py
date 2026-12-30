import json
from pathlib import Path

from app.ai.schemas import UnresolvedContradictionCandidate, UnsupportedCandidateDiagnostic
from app.schemas import (
    AnalyzeResponse,
    ContradictionItem,
    CriticalBlocker,
    EvidenceQuote,
    RequirementItem,
    VerificationFlags,
)
from app.services.clarify_loop import generate_questions

MOCK_PATH = Path(__file__).resolve().parents[2] / "docs" / "mock-response.json"


def _load_mock() -> AnalyzeResponse:
    return AnalyzeResponse.model_validate(json.loads(MOCK_PATH.read_text(encoding="utf-8")))


def _make_req(
    req_id: str,
    category: str,
    description: str,
    status: str,
    quote: str | None = None,
    clarification: str | None = None,
    flagged_reason: str | None = None,
) -> RequirementItem:
    evidence = (
        [EvidenceQuote(quote=quote, start_char=0, end_char=len(quote), line_number=1)]
        if quote
        else []
    )
    return RequirementItem(
        id=req_id,
        category=category,
        description=description,
        status=status,
        evidence=evidence,
        verification=VerificationFlags(
            quote_matched_exactly=bool(evidence),
            semantic_verified=False,
            flagged_reason=flagged_reason,
        ),
        clarification_needed=clarification,
    )


def test_prioritises_contradictions_and_blockers_deterministically() -> None:
    mock = _load_mock()
    first = generate_questions(mock.requirements, mock.contradictions, mock.critical_blockers)
    second = generate_questions(mock.requirements, mock.contradictions, mock.critical_blockers)

    assert len(first) > 0
    assert len(first) <= 8
    # Strict determinism across repeated runs.
    assert [q.model_dump() for q in first] == [q.model_dump() for q in second]
    # Sequential IDs in final order.
    assert [q.id for q in first] == [f"Q-{i:03d}" for i in range(1, len(first) + 1)]
    # Contradiction / timeline blocker is highest priority.
    assert first[0].priority == "Critical"
    assert first[0].category == "timeline"
    assert "REQ-004" in first[0].requirement_ids
    # Every question is phrased as a non-empty question ending with '?'.
    assert all(q.question.endswith("?") for q in first)
    # Cleanly confirmed REQ-002 must not generate a standalone question.
    assert all(q.requirement_ids != ["REQ-002"] for q in first)


def test_deduplicates_overlapping_contradiction_blocker_and_requirement() -> None:
    req_timeline = _make_req(
        "REQ-004",
        "timeline",
        "Target launch in 3 weeks vs 8 weeks.",
        "Unclear",
        quote="Target launch is in 3 weeks though we can take 8 weeks.",
        clarification="Confirm the firm launch deadline.",
        flagged_reason="Mutually conflicting target durations detected.",
    )
    req_missing = _make_req(
        "REQ-011",
        "revision_limits",
        "No revision limits defined.",
        "Missing",
        clarification="Agree on maximum included revision rounds.",
    )
    conflict = ContradictionItem(
        id="CON-001",
        requirement_ids=["REQ-004", "REQ-004"],
        description="3-week launch conflicts with 8-week schedule.",
        severity="Critical",
        evidence=req_timeline.evidence,
        verified=True,
    )
    blocker = CriticalBlocker(
        id="BLK-001",
        requirement_id="REQ-004",
        category="timeline",
        description="Conflicting 3-week vs 8-week launch window.",
        impact="Prevents sprint planning.",
    )

    questions = generate_questions([req_timeline, req_missing], [conflict], [blocker])
    timeline_questions = [q for q in questions if q.category == "timeline"]
    assert len(timeline_questions) == 1
    assert timeline_questions[0].priority == "Critical"
    assert "REQ-004" in timeline_questions[0].requirement_ids
    assert "CON-001" in timeline_questions[0].reason


def test_deduplicates_near_identical_missing_questions() -> None:
    reqs = [
        _make_req(
            "REQ-001",
            "budget",
            "Budget missing.",
            "Missing",
            clarification="What is the firm maximum budget and currency?",
        ),
        _make_req(
            "REQ-002",
            "budget",
            "Budget cap missing.",
            "Missing",
            clarification="What is the firm maximum budget and currency for the project?",
        ),
    ]
    questions = generate_questions(reqs, [], [])
    assert len(questions) == 1
    assert set(questions[0].requirement_ids) == {"REQ-001", "REQ-002"}


def test_handles_unsupported_and_unresolved_diagnostics_without_inventing_scope() -> None:
    reqs = [
        _make_req(
            "REQ-001",
            "objectives",
            "Build a customer booking portal.",
            "Confirmed",
            quote="Build a customer booking portal.",
        )
    ]
    unsupported = [
        UnsupportedCandidateDiagnostic(
            id="DIAG-001",
            diagnostic_type="unsupported_quote_candidate",
            category="features",
            description="Automated SMS reminders",
            original_status="Confirmed",
            cited_quotes=["send SMS alerts"],
            reason="Quote not found verbatim in original request.",
        )
    ]
    unresolved_conflicts = [
        UnresolvedContradictionCandidate(
            id="UCON-001",
            description="Fast turnaround vs extensive custom review.",
            severity="High",
            requirement_categories=["timeline"],
            linked_requirement_ids=["REQ-001"],
            reason="Could not link to two grounded requirements.",
        )
    ]

    questions = generate_questions(
        reqs,
        [],
        [],
        unsupported_candidates=unsupported,
        unresolved_contradictions=unresolved_conflicts,
    )
    assert len(questions) == 2
    assert any("UCON-001" in q.reason for q in questions)
    assert any("DIAG-001" in q.reason for q in questions)
    # Diagnostic wording must ask the client to confirm, never assume it is in scope.
    diag_q = next(q for q in questions if "DIAG-001" in q.reason)
    assert "actually needed" in diag_q.question.lower()
    assert diag_q.question.endswith("?")


def test_avoids_technical_jargon_in_client_questions() -> None:
    reqs = [
        _make_req(
            "REQ-001",
            "constraints",
            "Needs to be fast.",
            "Unclear",
            quote="Needs to be fast.",
            clarification="Define target Core Web Vitals, WCAG level, DNS owner, and SLA expectations.",
        )
    ]
    questions = generate_questions(reqs, [], [])
    assert len(questions) == 1
    q = questions[0].question
    assert "Core Web Vitals" not in q
    assert "WCAG" not in q
    assert "DNS" not in q
    assert "SLA" not in q
