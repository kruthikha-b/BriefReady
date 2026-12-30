"""Unit tests for EvidenceGuard (backend/app/services/evidence_guard.py)."""

from datetime import datetime, timezone

from app.ai.schemas import UnsupportedCandidateDiagnostic
from app.schemas import (
    EditProvenance,
    EvidenceQuote,
    ProjectComponent,
    RequirementItem,
    VerificationFlags,
)
from app.services.evidence_guard import (
    guard_evidence_bundle,
    verify_component_evidence,
    verify_evidence,
)


def _quote(text: str, phrase: str, *, line_number: int | None = None) -> EvidenceQuote:
    start = text.index(phrase)
    return EvidenceQuote(
        quote=phrase,
        start_char=start,
        end_char=start + len(phrase),
        line_number=line_number,
    )


def test_exact_quote_verification_never_sets_semantic_verified() -> None:
    text = "Build a Stripe checkout flow in USD."
    req = RequirementItem(
        id="REQ-001",
        category="features",
        description="Accept USD payments via Stripe.",
        status="Confirmed",
        evidence=[_quote(text, "Stripe checkout flow in USD", line_number=99)],
        verification=VerificationFlags(
            quote_matched_exactly=False,
            semantic_verified=True,  # AI must never self-verify semantics
        ),
    )

    verified = verify_evidence(text, [req])
    assert len(verified) == 1
    item = verified[0]
    assert item.status == "Confirmed"
    assert item.evidence[0].line_number == 1
    assert item.verification.quote_matched_exactly is True
    assert item.verification.semantic_verified is False
    assert "does not prove semantic correctness" in item.verification.note.lower()


def test_multiline_crlf_and_unicode_quotes_verify_exact_offsets() -> None:
    text = "Café app 🚀\r\nSupport “INR ₹” pricing\nand日本語 labels."
    phrase_1 = "Café app 🚀"
    phrase_2 = "Support “INR ₹” pricing\nand日本語 labels."
    req = RequirementItem(
        id="REQ-001",
        category="features",
        description="Support café branding, INR pricing, and Japanese labels.",
        status="Confirmed",
        evidence=[_quote(text, phrase_1), _quote(text, phrase_2)],
    )

    verified = verify_evidence(text, [req])[0]
    assert verified.verification.quote_matched_exactly is True
    assert verified.verification.semantic_verified is False
    assert verified.evidence[0].line_number == 1
    assert verified.evidence[1].line_number == 2
    for ev in verified.evidence:
        assert text[ev.start_char : ev.end_char] == ev.quote


def test_unique_drifted_offset_is_relocated_accurately() -> None:
    text = "Intro line.\nBudget cap is $15,000 USD."
    phrase = "Budget cap is $15,000 USD."
    req = RequirementItem(
        id="REQ-001",
        category="budget",
        description="Hard cap of $15,000 USD.",
        status="Confirmed",
        evidence=[EvidenceQuote(quote=phrase, start_char=0, end_char=5, line_number=1)],
    )

    verified = verify_evidence(text, [req])[0]
    assert verified.status == "Confirmed"
    assert verified.verification.quote_matched_exactly is True
    ev = verified.evidence[0]
    assert text[ev.start_char : ev.end_char] == phrase
    assert ev.line_number == 2
    assert "relocated" in (verified.verification.flagged_reason or "").lower()


def test_duplicate_exact_quote_is_flagged_as_ambiguous() -> None:
    text = "Phase 1 needs Stripe checkout.\nPhase 2 also mentions Stripe checkout."
    second_start = text.rfind("Stripe checkout")
    req = RequirementItem(
        id="REQ-001",
        category="features",
        description="Include Stripe checkout.",
        status="Confirmed",
        evidence=[
            EvidenceQuote(
                quote="Stripe checkout",
                start_char=second_start,
                end_char=second_start + len("Stripe checkout"),
                line_number=2,
            )
        ],
    )

    verified = verify_evidence(text, [req])[0]
    assert verified.verification.quote_matched_exactly is True
    assert verified.verification.semantic_verified is False
    assert verified.evidence[0].start_char == second_start
    assert "ambiguous" in (verified.verification.flagged_reason or "").lower()


def test_duplicate_wrong_offset_quote_is_downgraded_not_guessed() -> None:
    text = "Stripe checkout in phase 1.\nStripe checkout in phase 2."
    req = RequirementItem(
        id="REQ-001",
        category="features",
        description="Include Stripe checkout.",
        status="Confirmed",
        evidence=[EvidenceQuote(quote="Stripe checkout", start_char=0, end_char=4)],
    )

    verified = verify_evidence(text, [req])[0]
    assert verified.status == "Unclear"
    assert verified.verification.quote_matched_exactly is False
    assert "ambiguous" in (verified.verification.flagged_reason or "").lower()


def test_whitespace_normalised_quote_retains_original_slice_and_downgrades() -> None:
    text = "We need an online\n  storefront   with\tStripe checkout."
    raw_slice = "online\n  storefront   with\tStripe checkout."
    req = RequirementItem(
        id="REQ-001",
        category="objectives",
        description="Build an online storefront with Stripe checkout.",
        status="Confirmed",
        evidence=[
            EvidenceQuote(
                quote="online storefront with Stripe checkout.",
                start_char=0,
                end_char=10,
            )
        ],
    )

    verified = verify_evidence(text, [req])[0]
    assert verified.status == "Unclear"
    assert verified.verification.quote_matched_exactly is False
    assert verified.evidence[0].quote == raw_slice
    assert text[verified.evidence[0].start_char : verified.evidence[0].end_char] == raw_slice
    assert "whitespace" in (verified.verification.flagged_reason or "").lower()


def test_unsupported_in_bounds_quote_downgrades_confirmed_to_unclear() -> None:
    text = "Build a marketing website for our bakery."
    req = RequirementItem(
        id="REQ-001",
        category="features",
        description="Include free international express shipping.",
        status="Confirmed",
        evidence=[EvidenceQuote(quote="free international shipping", start_char=0, end_char=20)],
    )

    verified = verify_evidence(text, [req])[0]
    assert verified.status == "Unclear"
    assert verified.verification.quote_matched_exactly is False
    assert verified.verification.semantic_verified is False
    assert "unsupported" in (verified.verification.flagged_reason or "").lower()


def test_out_of_bounds_unlocatable_quote_is_moved_to_unsupported_diagnostics_in_bundle() -> None:
    text = "Short request."
    bad_req = RequirementItem(
        id="REQ-001",
        category="features",
        description="Fabricated feature.",
        status="Confirmed",
        evidence=[EvidenceQuote(quote="nonexistent feature", start_char=100, end_char=150)],
    )
    ai_diag = UnsupportedCandidateDiagnostic(
        id="DIAG-001",
        category="budget",
        description="Invented budget.",
        original_status="Confirmed",
        cited_quotes=["$999,999"],
        reason="Unmatched quote from AI stage.",
    )

    bundle = guard_evidence_bundle(
        text,
        [bad_req],
        unsupported_candidates=[ai_diag],
    )
    assert bundle.requirements == []
    assert len(bundle.unsupported_candidates) == 2
    assert bundle.unsupported_candidates[0].id == "DIAG-001"
    assert bundle.unsupported_candidates[1].id == "DIAG-002"
    assert bundle.unsupported_candidates[1].promoted_to_confirmed is False

    # Standalone verify_evidence safely demotes out-of-bounds item so it cannot be Confirmed.
    standalone = verify_evidence(text, [bad_req])[0]
    assert standalone.status == "Missing"
    assert standalone.evidence == []
    assert standalone.verification.quote_matched_exactly is False


def test_manual_edit_provenance_and_human_semantic_flag_are_preserved() -> None:
    text = "Build a booking portal."
    edited_at = datetime(2026, 12, 30, 1, 0, tzinfo=timezone.utc)
    prov = EditProvenance(
        source="manual_edit",
        edited_at=edited_at,
        edited_by="charitha",
        previous_value="Draft description",
        note="Human reviewed wording.",
    )
    req = RequirementItem(
        id="REQ-001",
        category="objectives",
        description="Build a booking portal.",
        status="Confirmed",
        evidence=[_quote(text, "booking portal")],
        verification=VerificationFlags(quote_matched_exactly=False, semantic_verified=True),
        edit_provenance=prov,
    )

    verified = verify_evidence(text, [req])[0]
    assert verified.verification.quote_matched_exactly is True
    assert verified.verification.semantic_verified is True
    assert verified.edit_provenance == prov


def test_verify_component_evidence_relocates_and_drops_invalid_spans() -> None:
    text = "Build an online store with an admin dashboard."
    comp = ProjectComponent(
        id="COMP-01",
        name="E-Commerce",
        confidence=0.95,
        evidence=[
            EvidenceQuote(quote="online store", start_char=0, end_char=5),
            EvidenceQuote(quote="ghost component", start_char=200, end_char=220),
        ],
    )

    checked = verify_component_evidence(text, [comp])[0]
    assert len(checked.evidence) == 1
    ev = checked.evidence[0]
    assert text[ev.start_char : ev.end_char] == "online store"


def test_optional_missing_line_number_is_not_flagged_as_error_and_diag_ids_do_not_collide() -> None:
    text = "Build a Stripe checkout."
    clean_req = RequirementItem(
        id="REQ-001",
        category="features",
        description="Stripe checkout.",
        status="Confirmed",
        evidence=[_quote(text, "Stripe checkout", line_number=None)],
    )
    verified = verify_evidence(text, [clean_req])[0]
    assert verified.verification.quote_matched_exactly is True
    assert verified.evidence[0].line_number == 1
    assert verified.verification.flagged_reason is None

    bad_req = RequirementItem(
        id="REQ-002",
        category="budget",
        description="Bad out-of-bounds claim.",
        status="Confirmed",
        evidence=[EvidenceQuote(quote="missing quote", start_char=100, end_char=120)],
    )
    existing_diag = UnsupportedCandidateDiagnostic(
        id="DIAG-005",
        category="scope",
        description="Non-contiguous diagnostic.",
        original_status="Confirmed",
        cited_quotes=["ghost"],
        reason="Unmatched.",
    )
    bundle = guard_evidence_bundle(text, [clean_req, bad_req], unsupported_candidates=[existing_diag])
    diag_ids = [d.id for d in bundle.unsupported_candidates]
    assert diag_ids == ["DIAG-005", "DIAG-006"]

