"""Unit tests for Contradiction Checker (backend/app/services/contradiction_checker.py)."""

from datetime import datetime, timezone

from app.ai.schemas import UnresolvedContradictionCandidate
from app.schemas import (
    ContradictionItem,
    EditProvenance,
    EvidenceQuote,
    RequirementItem,
    VerificationFlags,
)
from app.services.contradiction_checker import detect_contradictions, process_contradictions


def _req(
    req_id: str,
    category: str,
    text: str,
    quote: str,
    *,
    status: str = "Confirmed",
    edit_provenance: EditProvenance | None = None,
) -> RequirementItem:
    start = text.index(quote)
    return RequirementItem(
        id=req_id,
        category=category,
        description=quote,
        status=status,  # type: ignore[arg-type]
        evidence=[
            EvidenceQuote(
                quote=quote,
                start_char=start,
                end_char=start + len(quote),
                line_number=text[:start].count("\n") + 1,
            )
        ],
        verification=VerificationFlags(quote_matched_exactly=True, semantic_verified=False),
        edit_provenance=edit_provenance or EditProvenance(),
    )


def test_conflicting_confirmed_timelines_are_reclassified_to_unclear() -> None:
    text = (
        "The entire project must be delivered within 3 weeks.\n"
        "The entire project must be delivered within 8 weeks."
    )
    r1 = _req("REQ-001", "timeline", text, "The entire project must be delivered within 3 weeks.")
    r2 = _req("REQ-002", "timeline", text, "The entire project must be delivered within 8 weeks.")

    result = process_contradictions(text, [r1, r2])
    assert len(result.contradictions) == 1
    con = result.contradictions[0]
    assert con.id == "CON-001"
    assert set(con.requirement_ids) == {"REQ-001", "REQ-002"}
    assert con.verified is True
    assert len(con.evidence) == 2

    # Both conflicting requirements MUST become Unclear and keep original quotes.
    assert set(result.reclassified_requirement_ids) == {"REQ-001", "REQ-002"}
    for req in result.requirements:
        assert req.status == "Unclear"
        assert len(req.evidence) == 1
        assert "CON-001" in (req.verification.flagged_reason or "")
        assert "To be confirmed" in (req.verification.flagged_reason or "")


def test_word_number_deadlines_and_budget_and_include_exclude_conflicts() -> None:
    text = (
        "Delivery is needed within three weeks.\n"
        "Actually we can wait up to eight weeks.\n"
        "Hard budget is $8k.\n"
        "Maximum budget allowed is $25,000 USD.\n"
        "The app must support iOS.\n"
        "iOS is out of scope for phase one."
    )
    reqs = [
        _req("REQ-001", "timeline", text, "Delivery is needed within three weeks."),
        _req("REQ-002", "timeline", text, "Actually we can wait up to eight weeks."),
        _req("REQ-003", "budget", text, "Hard budget is $8k."),
        _req("REQ-004", "budget", text, "Maximum budget allowed is $25,000 USD."),
        _req("REQ-005", "features", text, "The app must support iOS."),
        _req("REQ-006", "exclusions", text, "iOS is out of scope for phase one."),
    ]

    result = process_contradictions(text, reqs)
    assert len(result.contradictions) == 3
    pairs = {frozenset(c.requirement_ids) for c in result.contradictions}
    assert frozenset({"REQ-001", "REQ-002"}) in pairs
    assert frozenset({"REQ-003", "REQ-004"}) in pairs
    assert frozenset({"REQ-005", "REQ-006"}) in pairs
    assert all(r.status == "Unclear" for r in result.requirements)


def test_phase_distinct_timelines_are_not_flagged_as_conflicts() -> None:
    text = "Phase 1 must launch in 3 weeks.\nPhase 2 must launch in 8 weeks."
    reqs = [
        _req("REQ-001", "timeline", text, "Phase 1 must launch in 3 weeks."),
        _req("REQ-002", "timeline", text, "Phase 2 must launch in 8 weeks."),
    ]

    assert detect_contradictions(text, reqs) == []


def test_calendar_date_conflict_is_detected() -> None:
    text = "Launch by March 30, 2027.\nFinal delivery date is June 15, 2027."
    reqs = [
        _req("REQ-001", "timeline", text, "Launch by March 30, 2027."),
        _req("REQ-002", "timeline", text, "Final delivery date is June 15, 2027."),
    ]

    result = process_contradictions(text, reqs)
    assert len(result.contradictions) == 1
    assert result.contradictions[0].severity == "Critical"


def test_candidate_contradiction_with_missing_or_single_req_never_invents_links() -> None:
    text = "Build a ceramics storefront.\nDelivery is urgent.\nExtra notes."
    r_obj = _req("REQ-001", "objectives", text, "Build a ceramics storefront.")
    r_time = _req("REQ-002", "timeline", text, "Delivery is urgent.", status="Unclear")
    r_miss = RequirementItem(
        id="REQ-003",
        category="budget",
        description="Missing budget.",
        status="Missing",
        evidence=[],
    )

    bad_candidate = ContradictionItem(
        id="CON-001",
        requirement_ids=["REQ-002", "REQ-003"],  # REQ-003 is Missing (not grounded)
        description="Unverified conflict involving missing item.",
        severity="High",
        evidence=[r_time.evidence[0]],
        verified=False,
    )

    result = process_contradictions(
        text,
        [r_obj, r_time, r_miss],
        candidate_contradictions=[bad_candidate],
    )
    assert result.contradictions == []
    assert len(result.unresolved_contradictions) == 1
    unres = result.unresolved_contradictions[0]
    assert unres.id == "CON-U001"
    assert unres.linked_requirement_ids == ["REQ-002"]
    assert "REQ-001" not in unres.linked_requirement_ids
    assert "REQ-003" not in unres.linked_requirement_ids
    assert unres.verified is False


def test_unresolved_ai_candidate_is_preserved_and_high_severity_downgrades_single_confirmed() -> None:
    text = "Target launch is 3 weeks or 8 weeks depending on checkout."
    r_time = _req("REQ-001", "timeline", text, "Target launch is 3 weeks or 8 weeks depending on checkout.")
    ai_unres = UnresolvedContradictionCandidate(
        id="CON-U001",
        description="Single sentence expresses opposing launch durations.",
        severity="Critical",
        requirement_categories=["timeline"],
        linked_requirement_ids=["REQ-001"],
        evidence=r_time.evidence,
        reason="Single grounded requirement contains both windows.",
    )

    result = process_contradictions(text, [r_time], unresolved_candidates=[ai_unres])
    assert result.contradictions == []
    assert len(result.unresolved_contradictions) == 1
    assert result.unresolved_contradictions[0].linked_requirement_ids == ["REQ-001"]
    assert result.requirements[0].status == "Unclear"
    assert "CON-U001" in (result.requirements[0].verification.flagged_reason or "")


def test_resolved_contradiction_and_manual_edit_provenance_are_respected() -> None:
    text = "Launch in 3 weeks.\nLaunch in 8 weeks."
    prov = EditProvenance(
        source="manual_edit",
        edited_at=datetime(2026, 12, 30, 1, 0, tzinfo=timezone.utc),
        edited_by="charitha",
        note="Client confirmed 8 weeks.",
    )
    r1 = _req("REQ-001", "timeline", text, "Launch in 3 weeks.")
    r2 = _req("REQ-002", "timeline", text, "Launch in 8 weeks.", edit_provenance=prov)
    resolved = ContradictionItem(
        id="CON-001",
        requirement_ids=["REQ-001", "REQ-002"],
        description="Client resolved 3 vs 8 weeks.",
        severity="Critical",
        evidence=r1.evidence + r2.evidence,
        verified=True,
        resolution_status="Resolved",
    )

    result = process_contradictions(text, [r1, r2], candidate_contradictions=[resolved])
    assert len(result.contradictions) == 1
    assert result.contradictions[0].resolution_status == "Resolved"
    assert result.reclassified_requirement_ids == []
    assert result.requirements[1].edit_provenance == prov


def test_unrelated_requirement_link_is_rejected_by_span_overlap_check() -> None:
    text = "Build a ceramics store.\nLaunch in 3 weeks.\nLaunch in 8 weeks."
    r_obj = _req("REQ-001", "objectives", text, "Build a ceramics store.")
    r_t1 = _req("REQ-002", "timeline", text, "Launch in 3 weeks.")
    r_t2 = _req("REQ-003", "timeline", text, "Launch in 8 weeks.")

    bad_cand = ContradictionItem(
        id="CON-001",
        requirement_ids=["REQ-001", "REQ-002"],  # REQ-001 has no overlapping evidence
        description="Mislabeled objective conflict.",
        severity="High",
        evidence=[r_t1.evidence[0]],
        verified=False,
    )

    result = process_contradictions(text, [r_obj, r_t1, r_t2], candidate_contradictions=[bad_cand])
    # REQ-001 must remain Confirmed and must NOT be dragged into CON-U001 or CON-001.
    req_by_id = {r.id: r for r in result.requirements}
    assert req_by_id["REQ-001"].status == "Confirmed"
    assert any(u.linked_requirement_ids == ["REQ-002"] for u in result.unresolved_contradictions)
    # Deterministic check still catches the real REQ-002 vs REQ-003 timeline conflict.
    assert len(result.contradictions) == 1
    assert set(result.contradictions[0].requirement_ids) == {"REQ-002", "REQ-003"}


def test_recurring_cost_different_currency_native_mobile_and_no_later_than_no_false_positives() -> None:
    text = (
        "Build budget is $15,000 USD.\n"
        "Hosting costs $500 monthly.\n"
        "Alternate quote is €20,000 EUR.\n"
        "We need a mobile app for iOS with no later than June 1.\n"
        "Native mobile app is out of scope."
    )
    reqs = [
        _req("REQ-001", "budget", text, "Build budget is $15,000 USD."),
        _req("REQ-002", "budget", text, "Hosting costs $500 monthly."),
        _req("REQ-003", "budget", text, "Alternate quote is €20,000 EUR."),
        _req("REQ-004", "features", text, "We need a mobile app for iOS with no later than June 1."),
        _req("REQ-005", "exclusions", text, "Native mobile app is out of scope."),
    ]

    assert detect_contradictions(text, reqs) == []

