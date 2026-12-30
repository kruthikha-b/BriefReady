"""Focused regression tests for applicability, EvidenceGuard relevance,
conditional alternatives, partial-dimension scoring, blocker prioritisation,
and risk deduplication."""

from types import SimpleNamespace

from app.ai.dimensions import build_applicable_dimensions, evaluate_contextual_dimensions
from app.schemas import (
    ApplicableDimension,
    ContradictionItem,
    EvidenceQuote,
    RequirementItem,
    UnsupportedCandidateReview,
    VerificationFlags,
)
from app.services.contradiction_checker import process_contradictions
from app.services.evidence_guard import verify_evidence
from app.services.scope_lens import assess_scope_detailed


def _dim(key: str, label: str, *, required: bool = True) -> ApplicableDimension:
    return ApplicableDimension(key=key, label=label, required=required, reason=f"Reason for {label}.")


def _req(
    req_id: str,
    category: str,
    text: str,
    quote: str,
    *,
    status: str = "Confirmed",
    description: str | None = None,
    exact: bool = True,
    flagged_reason: str | None = None,
) -> RequirementItem:
    evidence = []
    if status != "Missing":
        start = text.index(quote)
        evidence = [
            EvidenceQuote(
                quote=quote,
                start_char=start,
                end_char=start + len(quote),
                line_number=text[:start].count("\n") + 1,
            )
        ]
    return RequirementItem(
        id=req_id,
        category=category,
        description=description or quote,
        status=status,  # type: ignore[arg-type]
        evidence=evidence,
        verification=VerificationFlags(
            quote_matched_exactly=exact if evidence else False,
            semantic_verified=False,
            flagged_reason=flagged_reason,
        ),
    )


# ---------------------------------------------------------------------------
# 1. Missing vs. Not Applicable + written approval workflow separation
# ---------------------------------------------------------------------------


def test_absence_of_statement_never_marks_essential_dimensions_not_applicable() -> None:
    text = "Build an online storefront for our handmade ceramics shop."
    base = build_applicable_dimensions(["E-Commerce"])

    ai_assessments = [
        SimpleNamespace(
            key="acceptance_criteria",
            applicable=False,
            required=False,
            reason="Not mentioned in the client request.",
        ),
        SimpleNamespace(
            key="responsibilities",
            applicable=False,
            required=False,
            reason="Absent from the pasted message.",
        ),
        SimpleNamespace(
            key="scope",
            applicable=False,
            required=False,
            reason="Not specified yet.",
        ),
        SimpleNamespace(
            key="exclusions",
            applicable=False,
            required=False,
            reason="Not stated in the client request.",
        ),
        SimpleNamespace(
            key="payment_tax_checkout",
            applicable=False,
            required=False,
            reason="Not mentioned in the request.",
        ),
        SimpleNamespace(
            key="written_scope_confirmation",
            applicable=False,
            required=False,
            reason="Not mentioned.",
        ),
    ]

    refined = evaluate_contextual_dimensions(text, base, ["objectives"], ai_assessments)
    by_key = {d.key: d for d in refined}

    for essential in ("acceptance_criteria", "responsibilities", "scope", "exclusions", "payment_tax_checkout"):
        assert by_key[essential].required is True
        assert "missing information" in by_key[essential].reason.lower() or "absence" in by_key[essential].reason.lower()

    # Written scope confirmation is explicitly framed as a separate approval workflow step.
    assert "separate written scope approval workflow step" in by_key["written_scope_confirmation"].reason.lower()
    assert "not a technical deliverable" in by_key["written_scope_confirmation"].reason.lower()


# ---------------------------------------------------------------------------
# 2. Physical-product e-commerce fulfilment assessment
# ---------------------------------------------------------------------------


def test_physical_product_ecommerce_activates_contextual_fulfilment_without_assuming_shipping() -> None:
    text = "Build an online storefront for our handmade ceramics shop with Stripe checkout."
    base = build_applicable_dimensions(["E-Commerce"])
    refined = evaluate_contextual_dimensions(text, base, ["objectives", "features"], [])
    fulfilment = next(d for d in refined if d.key == "shipping_fulfillment")

    assert fulfilment.required is True
    assert "pickup" in fulfilment.reason.lower()
    assert "without assuming shipping is required" in fulfilment.reason.lower()


def test_digital_only_ecommerce_marks_physical_fulfilment_not_applicable() -> None:
    text = "Build an online store for digital downloads and e-books only."
    base = build_applicable_dimensions(["E-Commerce"])
    refined = evaluate_contextual_dimensions(text, base, ["objectives"], [])
    fulfilment = next(d for d in refined if d.key == "shipping_fulfillment")

    assert fulfilment.required is False
    assert "digital-only" in fulfilment.reason.lower()


# ---------------------------------------------------------------------------
# 3. Optional features vs. mandatory requirements
# ---------------------------------------------------------------------------


def test_optional_features_do_not_penalize_readiness_or_create_blockers() -> None:
    text = "Build a ceramics storefront. Optional: gift wrapping toggle if budget allows."
    dims = [_dim("features", "Features")]
    r_mandatory = _req("REQ-001", "features", text, "Build a ceramics storefront.")
    r_optional = _req(
        "REQ-002",
        "features",
        text,
        "Optional: gift wrapping toggle if budget allows.",
        status="Unclear",
        description="Optional: gift wrapping toggle if budget allows.",
    )

    result = assess_scope_detailed(dims, [r_mandatory, r_optional], [])
    assert result.readiness.score == 100.0
    assert result.critical_blockers == []
    assert result.risks == []
    assert result.unresolved_decisions == []
    assert "optional/nice-to-have" in result.readiness.reasoning.lower()


# ---------------------------------------------------------------------------
# 4. Critical blocker prioritisation
# ---------------------------------------------------------------------------


def test_vague_design_preference_does_not_make_clear_objective_a_critical_blocker() -> None:
    text = "Build a ceramics storefront. The site should look modern."
    dims = [_dim("objectives", "Objectives"), _dim("constraints", "Constraints")]
    r_obj_clear = _req("REQ-001", "objectives", text, "Build a ceramics storefront.")
    r_style_vague = _req(
        "REQ-002",
        "objectives",
        text,
        "The site should look modern.",
        status="Unclear",
        description="The site should look modern.",
    )
    r_constraint_vague = _req(
        "REQ-003",
        "constraints",
        text,
        "The site should look modern.",
        status="Unclear",
        description="Clean visual design.",
    )

    result = assess_scope_detailed(dims, [r_obj_clear, r_style_vague, r_constraint_vague], [])
    assert not any(b.category == "objectives" for b in result.critical_blockers)
    assert not any(b.requirement_id == "REQ-002" for b in result.critical_blockers)


# ---------------------------------------------------------------------------
# 5. Partial-dimension scoring
# ---------------------------------------------------------------------------


def test_partial_dimension_scoring_mixed_confirmed_unresolved_and_unsupported() -> None:
    text = "Build a ceramics storefront with Stripe checkout and modern design."
    dims = [_dim("features", "Features"), _dim("payment_tax_checkout", "Payments")]
    reqs = [
        _req("REQ-001", "features", text, "Build a ceramics storefront"),
        _req("REQ-002", "features", text, "modern design", status="Unclear"),
        _req("REQ-003", "payment_tax_checkout", text, "Stripe checkout"),
    ]
    unsup = [
        UnsupportedCandidateReview(
            id="DIAG-001",
            diagnostic_type="unsupported_quote_candidate",
            category="payment_tax_checkout",
            description="Claimed Apple Pay support.",
            original_status="Confirmed",
            cited_quotes=["Apple Pay"],
            reason="Quote not found verbatim.",
        )
    ]

    result = assess_scope_detailed(dims, reqs, [], unsupported_candidates=unsup)
    by_dim = {b.dimension: b for b in result.readiness.breakdown}

    # 1 Confirmed + 1 Unclear = 50.0% (neither 100% nor 0%).
    assert by_dim["features"].score == 50.0
    # 1 Confirmed + 1 unsupported quote diagnostic = 50.0% (cannot award 100%!).
    assert by_dim["payment_tax_checkout"].score == 50.0
    assert result.readiness.score == 50.0


# ---------------------------------------------------------------------------
# 6 & 7. Conditional timelines, misleading labels, and risk/blocker deduplication
# ---------------------------------------------------------------------------


def test_conditional_timeline_avoids_conflict_labels_and_deduplicates_risks() -> None:
    text = (
        "Target launch is in 3 weeks, "
        "though we can take 8 weeks if checkout requires extra work."
    )
    r1 = _req("REQ-001", "timeline", text, "Target launch is in 3 weeks", status="Unclear")
    r2 = _req(
        "REQ-002",
        "timeline",
        text,
        "though we can take 8 weeks if checkout requires extra work",
        status="Unclear",
    )
    ai_cand = ContradictionItem(
        id="CON-001",
        requirement_ids=["REQ-001", "REQ-002"],
        description="Launch mentions 3 weeks and 8 weeks.",
        severity="Critical",
        evidence=[r1.evidence[0], r2.evidence[0]],
        verified=False,
    )

    conflict_res = process_contradictions(text, [r1, r2], candidate_contradictions=[ai_cand])
    assert conflict_res.contradictions == []
    assert len(conflict_res.unresolved_contradictions) == 1
    assert "conditional alternative" in conflict_res.unresolved_contradictions[0].reason.lower()

    # Requirements must NOT carry misleading "Conflict detected" labels.
    for req in conflict_res.requirements:
        assert "conflict detected" not in (req.verification.flagged_reason or "").lower()
        assert "conditional alternative" in (req.verification.flagged_reason or "").lower()
        assert req.clarification_needed

    dims = [_dim("timeline", "Timeline")]
    scope_res = assess_scope_detailed(
        dims,
        conflict_res.requirements,
        conflict_res.contradictions,
        unresolved_contradictions=conflict_res.unresolved_contradictions,
    )
    # Conditional extension must NOT become a hard critical blocker or contradiction risk.
    assert scope_res.critical_blockers == []
    assert not any(r.category == "contradiction" for r in scope_res.risks)
    timeline_risks = [r for r in scope_res.risks if r.category == "timeline"]
    assert len(timeline_risks) == 1


def test_genuine_timeline_conflict_merges_into_single_deduplicated_risk() -> None:
    text = (
        "The entire project must be delivered within 3 weeks.\n"
        "The entire project must be delivered within 8 weeks."
    )
    r1 = _req("REQ-001", "timeline", text, "The entire project must be delivered within 3 weeks.")
    r2 = _req("REQ-002", "timeline", text, "The entire project must be delivered within 8 weeks.")

    conflict_res = process_contradictions(text, [r1, r2])
    assert len(conflict_res.contradictions) == 1

    scope_res = assess_scope_detailed(
        [_dim("timeline", "Timeline")],
        conflict_res.requirements,
        conflict_res.contradictions,
    )
    assert len(scope_res.risks) == 1
    assert scope_res.risks[0].severity == "Critical"
    assert set(scope_res.risks[0].requirement_ids) == {"REQ-001", "REQ-002"}
    assert len(scope_res.critical_blockers) == 1


# ---------------------------------------------------------------------------
# 8. Evidence relevance (exact string match != semantic support)
# ---------------------------------------------------------------------------


def test_exact_but_irrelevant_or_mismatched_quote_is_flagged_and_downgraded() -> None:
    text = "Build a ceramics storefront. Client will provide product photos."
    # Exact quote exists verbatim, but asserts a $15,000 budget not present in the quote!
    bad_money_req = _req(
        "REQ-001",
        "budget",
        text,
        "Build a ceramics storefront.",
        status="Confirmed",
        description="Hard budget cap of $15,000 USD.",
    )
    # Exact quote exists verbatim, but shares zero key terms with FaceID claim!
    irrelevant_req = _req(
        "REQ-002",
        "auth_security",
        text,
        "product photos",
        status="Confirmed",
        description="Biometric FaceID login with hardware enclave encryption.",
    )
    # Legitimate quote with overlapping terms stays Confirmed, semantic_verified remains False.
    good_req = _req(
        "REQ-003",
        "objectives",
        text,
        "Build a ceramics storefront.",
        status="Confirmed",
        description="Build an online ceramics storefront.",
    )

    verified = verify_evidence(text, [bad_money_req, irrelevant_req, good_req])
    by_id = {r.id: r for r in verified}

    assert by_id["REQ-001"].status == "Unclear"
    assert by_id["REQ-001"].verification.quote_matched_exactly is True
    assert by_id["REQ-001"].verification.semantic_verified is False
    assert "relevance mismatch" in (by_id["REQ-001"].verification.flagged_reason or "").lower()

    assert by_id["REQ-002"].status == "Unclear"
    assert by_id["REQ-002"].verification.quote_matched_exactly is True
    assert by_id["REQ-002"].verification.semantic_verified is False
    assert "relevance mismatch" in (by_id["REQ-002"].verification.flagged_reason or "").lower()

    assert by_id["REQ-003"].status == "Confirmed"
    assert by_id["REQ-003"].verification.quote_matched_exactly is True
    assert by_id["REQ-003"].verification.semantic_verified is False
