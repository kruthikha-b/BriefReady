import json
from datetime import datetime, timezone
from pathlib import Path

from app.ai.schemas import UnsupportedCandidateDiagnostic
from app.schemas import (
    UNRESOLVED_TEXT,
    AnalyzeResponse,
    ContradictionItem,
    EditProvenance,
    EvidenceQuote,
    RequirementItem,
    VerificationFlags,
)
from app.services.brief_builder import build_brief_and_checklists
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
    *,
    exact: bool = True,
    semantic: bool = False,
    flagged_reason: str | None = None,
    clarification: str | None = None,
    edit_provenance: EditProvenance | None = None,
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
            quote_matched_exactly=exact if evidence else False,
            semantic_verified=semantic,
            flagged_reason=flagged_reason,
        ),
        clarification_needed=clarification,
        edit_provenance=edit_provenance or EditProvenance(),
    )


def test_confirmed_only_brief_and_unresolved_fields_use_to_be_confirmed() -> None:
    reqs = [
        _make_req(
            "REQ-001",
            "objectives",
            "Build an online ceramics store.",
            "Confirmed",
            quote="online ceramics store",
            exact=True,
            semantic=False,  # Matches EvidenceGuard behavior (never sets semantic_verified=True for AI).
        ),
        _make_req(
            "REQ-002",
            "budget",
            "Budget roughly $8k maybe flexible.",
            "Unclear",
            quote="roughly $8k maybe flexible",
            clarification="Confirm budget cap.",
        ),
        _make_req("REQ-003", "acceptance_criteria", "No acceptance criteria stated.", "Missing"),
        _make_req("REQ-004", "exclusions", "No exclusions stated.", "Missing"),
        _make_req("REQ-005", "revision_limits", "No revision limits stated.", "Missing"),
        _make_req("REQ-006", "responsibilities", "No responsibilities matrix.", "Missing"),
        _make_req("REQ-007", "written_scope_confirmation", "No sign-off process.", "Missing"),
    ]
    questions = generate_questions(reqs, [], [])
    brief, deliverables, pending = build_brief_and_checklists(reqs, questions)

    assert brief.objectives.status == "Confirmed"
    assert "online ceramics store" in brief.objectives.value.lower()
    for field_name in (
        "budget",
        "timeline",
        "responsibilities",
        "acceptance_criteria",
        "exclusions",
        "revision_limits",
    ):
        section = getattr(brief, field_name)
        assert section.status == "To be confirmed"
        assert section.value == UNRESOLVED_TEXT

    assert len(deliverables) == 1
    assert deliverables[0].requirement_ids == ["REQ-001"]
    assert deliverables[0].status == "Confirmed"

    # Missing/Unclear items must only appear in pending_decisions.
    pending_ids = {rid for p in pending for rid in p.requirement_ids}
    assert "REQ-001" not in pending_ids
    assert {"REQ-002", "REQ-003", "REQ-004", "REQ-005", "REQ-006", "REQ-007"} <= pending_ids

    # Written scope confirmation is a client-ready draft containing confirmed + pending items.
    assert brief.written_scope_confirmation.status == "Partial"
    assert "DRAFT WRITTEN SCOPE CONFIRMATION" in brief.written_scope_confirmation.value
    assert "REQ-001" in brief.written_scope_confirmation.value
    assert "To be confirmed" in brief.written_scope_confirmation.value


def test_unverified_confirmed_requirement_and_unsupported_candidate_excluded_from_deliverables() -> None:
    reqs = [
        _make_req(
            "REQ-001",
            "features",
            "Unverified AI claim",
            "Confirmed",
            quote="claimed phrase",
            exact=False,
        ),
        _make_req(
            "REQ-002",
            "features",
            "Verified stock dashboard",
            "Confirmed",
            quote="stock dashboard",
            exact=True,
        ),
    ]
    unsupported = [
        UnsupportedCandidateDiagnostic(
            id="DIAG-001",
            diagnostic_type="unsupported_quote_candidate",
            category="features",
            description="Mobile push notifications",
            original_status="Confirmed",
            cited_quotes=["push alerts"],
            reason="Quote not found verbatim.",
        )
    ]

    brief, deliverables, pending = build_brief_and_checklists(
        reqs, [], unsupported_candidates=unsupported
    )
    assert [d.requirement_ids for d in deliverables] == [["REQ-002"]]
    assert brief.features.status == "Partial"
    assert "Unverified AI claim" in brief.features.value
    assert "To be confirmed:" in brief.features.value
    pending_req_ids = {rid for p in pending for rid in p.requirement_ids}
    assert "REQ-001" in pending_req_ids
    assert any("DIAG-001" in p.title for p in pending)


def test_contradictory_deadlines_never_appear_as_agreed_timeline() -> None:
    # Case 1: Two Confirmed timeline requirements with conflicting durations (2-arg signature).
    req_a = _make_req(
        "REQ-001",
        "timeline",
        "Launch in 3 weeks before holiday sale.",
        "Confirmed",
        quote="launch in 3 weeks",
    )
    req_b = _make_req(
        "REQ-002",
        "timeline",
        "Allow 8 weeks if checkout needs work.",
        "Confirmed",
        quote="allow 8 weeks",
    )
    brief, deliverables, pending = build_brief_and_checklists([req_a, req_b], [])
    assert brief.timeline.status == "To be confirmed"
    assert brief.timeline.value == UNRESOLVED_TEXT
    assert deliverables == []
    assert {rid for p in pending for rid in p.requirement_ids} == {"REQ-001", "REQ-002"}

    # Case 2: Explicit contradiction linking an Unclear timeline and Confirmed objective.
    obj = _make_req(
        "REQ-010",
        "objectives",
        "Launch handmade ceramics storefront.",
        "Confirmed",
        quote="handmade ceramics storefront",
    )
    tl = _make_req(
        "REQ-011",
        "timeline",
        "Target launch in 3 weeks or 8 weeks.",
        "Unclear",
        quote="3 weeks or 8 weeks",
    )
    conflict = ContradictionItem(
        id="CON-001",
        requirement_ids=["REQ-010", "REQ-011"],
        description="3-week launch deadline conflicts with 8-week schedule.",
        severity="Critical",
        evidence=tl.evidence,
        verified=True,
    )
    brief2, deliverables2, _ = build_brief_and_checklists(
        [obj, tl], [], contradictions=[conflict]
    )
    assert brief2.timeline.status == "To be confirmed"
    assert brief2.timeline.value == UNRESOLVED_TEXT
    assert [d.requirement_ids for d in deliverables2] == [["REQ-010"]]
    assert "conflicting statements must be resolved" in brief2.written_scope_confirmation.value.lower()


def test_manual_edit_provenance_is_preserved() -> None:
    edited_at = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)
    manual_req = _make_req(
        "REQ-001",
        "features",
        "Customer invoice PDF export added manually.",
        "Confirmed",
        quote="invoice",
        exact=False,
        edit_provenance=EditProvenance(
            source="manual_edit",
            edited_at=edited_at,
            edited_by="sulakshana",
            previous_value="To be confirmed",
        ),
    )
    brief, deliverables, _ = build_brief_and_checklists([manual_req], [])
    assert brief.features.edit_provenance.source == "manual_edit"
    assert "[manually edited]" in brief.features.value.lower()
    assert len(deliverables) == 1
    assert deliverables[0].edit_provenance.source == "manual_edit"
    assert "[manual edit]" in brief.written_scope_confirmation.value.lower()


def test_end_to_end_with_mock_fixture_validates_against_analyze_response() -> None:
    mock = _load_mock()
    questions = generate_questions(mock.requirements, mock.contradictions, mock.critical_blockers)
    brief, deliverables, pending = build_brief_and_checklists(mock.requirements, questions)

    updated_data = mock.model_dump()
    updated_data["prioritised_questions"] = [q.model_dump() for q in questions]
    updated_data["structured_brief"] = brief.model_dump()
    updated_data["confirmed_deliverables"] = [d.model_dump() for d in deliverables]
    updated_data["pending_decisions"] = [p.model_dump() for p in pending]

    validated = AnalyzeResponse.model_validate(updated_data)
    assert validated.structured_brief.timeline.value == UNRESOLVED_TEXT
    assert validated.structured_brief.budget.value == UNRESOLVED_TEXT
    assert {rid for d in validated.confirmed_deliverables for rid in d.requirement_ids} == {
        "REQ-001",
        "REQ-002",
    }
    assert all(p.status in ("Unclear", "Missing") for p in validated.pending_decisions)
    assert validated.structured_brief.written_scope_confirmation.status == "Partial"
