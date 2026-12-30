"""Unit tests for ScopeLens (backend/app/services/scope_lens.py)."""

from app.schemas import (
    ApplicableDimension,
    ContradictionItem,
    EvidenceQuote,
    RequirementItem,
    UnresolvedContradictionReview,
    UnsupportedCandidateReview,
    VerificationFlags,
)
from app.services.scope_lens import assess_scope, assess_scope_detailed


def _dim(key: str, label: str, *, required: bool = True) -> ApplicableDimension:
    return ApplicableDimension(key=key, label=label, required=required, reason=f"Reason for {label}.")


def _req(
    req_id: str,
    category: str,
    status: str,
    desc: str = "Sample requirement.",
    *,
    quote_matched: bool = True,
    start: int = 0,
    end: int = 5,
) -> RequirementItem:
    evidence = [EvidenceQuote(quote="quote", start_char=start, end_char=end)] if status != "Missing" else []
    return RequirementItem(
        id=req_id,
        category=category,
        description=desc,
        status=status,  # type: ignore[arg-type]
        evidence=evidence,
        verification=VerificationFlags(
            quote_matched_exactly=quote_matched if status != "Missing" else False,
            semantic_verified=False,
        ),
    )


def test_weighted_readiness_excludes_review_only_and_optional_dimensions() -> None:
    dims = [
        _dim("objectives", "Objectives"),            # weight 1.5
        _dim("features", "Features"),                # weight 2.0
        _dim("budget", "Budget"),                    # weight 1.5
        _dim("written_scope_confirmation", "Written Scope Confirmation"),  # weight 0.0 (review-only)
        _dim("nice_to_have", "Nice To Have", required=False),              # weight 0.0 (optional)
    ]
    reqs = [
        _req("REQ-001", "objectives", "Confirmed", "Goal defined."),
        _req("REQ-002", "features", "Confirmed", "Stripe checkout."),
        _req("REQ-003", "budget", "Missing", "No budget stated."),
        _req("REQ-004", "written_scope_confirmation", "Missing", "Sign-off pending."),
        _req("REQ-005", "nice_to_have", "Missing", "Optional theme."),
    ]

    # Total applicable weight = 1.5 + 2.0 + 1.5 = 5.0; resolved = 3.5 -> 70.0%
    readiness, blockers, _ = assess_scope(dims, reqs, [])
    assert readiness.score == 70.0
    assert readiness.level == "Mostly Ready"
    assert "not project feasibility" in readiness.reasoning.lower()
    assert "written scope confirmation" in readiness.reasoning.lower()

    by_dim = {b.dimension: b for b in readiness.breakdown}
    assert by_dim["written_scope_confirmation"].applicable is False
    assert by_dim["written_scope_confirmation"].weight == 0.0
    assert by_dim["nice_to_have"].applicable is False
    assert by_dim["nice_to_have"].weight == 0.0

    # written_scope_confirmation must NOT appear as a missing technical blocker.
    assert not any(b.category == "written_scope_confirmation" for b in blockers)
    # Missing budget IS a critical blocker.
    assert any(b.category == "budget" for b in blockers)


def test_duplicate_requirements_and_shared_hybrid_dimensions_are_not_double_counted() -> None:
    dims = [
        _dim("objectives", "Objectives"),
        _dim("content_assets", "Content Assets"),
        _dim("content_assets", "Content Assets"),  # duplicate shared hybrid dimension
    ]
    reqs = [
        _req("REQ-001", "objectives", "Confirmed", "Build ceramics storefront.", start=0, end=10),
        _req("REQ-002", "objectives", "Confirmed", "Build ceramics storefront.", start=0, end=10),  # duplicate
        _req("REQ-003", "content_assets", "Missing", "Assets missing."),
    ]

    readiness, _, _ = assess_scope(dims, reqs, [])
    # Total applicable weight = 1.5 (objectives) + 1.0 (content_assets) = 2.5; resolved = 1.5 -> 60.0%
    assert readiness.score == 60.0
    assert len([b for b in readiness.breakdown if b.dimension == "content_assets"]) == 1
    obj_item = next(b for b in readiness.breakdown if b.dimension == "objectives")
    assert obj_item.confirmed_count == 1
    assert "duplicate" in readiness.reasoning.lower()


def test_contradictions_unsupported_items_and_unclear_never_count_as_resolved() -> None:
    dims = [
        _dim("objectives", "Objectives"),  # 1.5 -> Confirmed & verified (resolved)
        _dim("timeline", "Timeline"),      # 1.5 -> Conflicted Confirmed (0)
        _dim("budget", "Budget"),          # 1.5 -> Unclear (0)
        _dim("scope", "Scope"),            # 1.5 -> Unverified quote_matched=False (0)
    ]
    reqs = [
        _req("REQ-001", "objectives", "Confirmed", "Build web app."),
        _req("REQ-002", "timeline", "Confirmed", "3 weeks."),
        _req("REQ-003", "timeline", "Confirmed", "8 weeks."),
        _req("REQ-004", "budget", "Unclear", "Around 8k maybe."),
        _req("REQ-005", "scope", "Confirmed", "Include SEO.", quote_matched=False),
    ]
    cons = [
        ContradictionItem(
            id="CON-001",
            requirement_ids=["REQ-002", "REQ-003"],
            description="Conflicting 3 vs 8 weeks.",
            severity="Critical",
            evidence=[],
            verified=True,
            resolution_status="Needs Client Review",
        )
    ]
    unsup = [
        UnsupportedCandidateReview(
            id="DIAG-001",
            category="scope",
            description="Unmatched free ads claim.",
            original_status="Confirmed",
            cited_quotes=["free ads"],
            reason="No matching source quote.",
        )
    ]
    unres_con = [
        UnresolvedContradictionReview(
            id="CON-U001",
            description="Potential scope ambiguity.",
            severity="Critical",
            requirement_categories=["scope"],
            linked_requirement_ids=[],
            reason="Unlinked conflict candidate.",
        )
    ]

    result = assess_scope_detailed(
        dims,
        reqs,
        cons,
        unresolved_contradictions=unres_con,
        unsupported_candidates=unsup,
    )
    # Resolved = 1.5 (objectives only) / 6.0 = 25.0%
    assert result.readiness.score == 25.0
    assert result.readiness.level == "Not Ready"

    # Blockers surfaced independently for contradiction, unresolved critical conflict, unsupported Confirmed, and unclear budget.
    blocker_cats = {b.category for b in result.critical_blockers}
    assert "contradiction" in blocker_cats
    assert "scope" in blocker_cats
    assert "budget" in blocker_cats

    # Risks cover deadline, budget, scope, contradiction, and extraction failures.
    risk_cats = {r.category for r in result.risks}
    assert {"timeline", "budget", "scope", "contradiction"}.issubset(risk_cats)
    assert len(result.unresolved_decisions) >= 3


def test_critical_blockers_are_reported_independently_of_high_completeness_score() -> None:
    dims = [_dim("objectives", "Objectives"), _dim("features", "Features")]
    reqs = [
        _req("REQ-001", "objectives", "Confirmed", "Goal."),
        _req("REQ-002", "features", "Confirmed", "Feature."),
    ]
    unsup = [
        UnsupportedCandidateReview(
            id="DIAG-001",
            category="shipping_fulfillment",
            description="Unsupported shipping claim.",
            original_status="Confirmed",
            cited_quotes=["free shipping"],
            reason="Quote not found.",
        )
    ]

    readiness, blockers, _ = assess_scope(dims, reqs, [], unsupported_candidates=unsup)
    assert readiness.score == 100.0
    assert len(blockers) == 1
    assert blockers[0].category == "shipping_fulfillment"
    assert "independently" in readiness.reasoning.lower()


def test_custom_dimension_weight_override_is_supported() -> None:
    dims = [_dim("objectives", "Objectives"), _dim("timeline", "Timeline")]
    reqs = [
        _req("REQ-001", "objectives", "Confirmed", "Goal."),
        _req("REQ-002", "timeline", "Missing", "Missing deadline."),
    ]

    readiness, _, _ = assess_scope(
        dims,
        reqs,
        [],
        dimension_weights={"objectives": 1.0, "timeline": 3.0},
    )
    assert readiness.score == 25.0


def test_multi_item_dimension_avoids_pre_rounding_drift() -> None:
    dims = [_dim("features", "Features")]  # weight 2.0
    reqs = [
        _req("REQ-001", "features", "Confirmed", "Feature A.", start=0, end=5),
        _req("REQ-002", "features", "Unclear", "Feature B.", start=6, end=11),
        _req("REQ-003", "features", "Missing", "Feature C."),
    ]
    readiness, _, _ = assess_scope(dims, reqs, [])
    # Exact 1/3 -> 33.3% (not drifted 0.333 * 2.0 / 2.0 rounding issues)
    assert readiness.score == 33.3

