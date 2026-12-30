"""Focused regression tests for feature/final-refinements reliability fixes."""

import json
from types import SimpleNamespace
from typing import Any, List

from app.ai import (
    GeminiStructuredClient,
    analyze_request_candidates,
    build_applicable_dimensions,
    extract_requirements_bundle,
)
from app.ai.prompts import EXTRACTION_SYSTEM_INSTRUCTION, build_extraction_prompt
from app.schemas import (
    UNRESOLVED_TEXT,
    AnalyzeResponse,
    ContradictionItem,
    EvidenceQuote,
    RequirementItem,
    VerificationFlags,
)
from app.services.brief_builder import build_brief_and_checklists
from app.services.clarify_loop import generate_questions
from app.services.contradiction_checker import process_contradictions
from app.services.evidence_guard import guard_evidence_bundle
from app.services.scope_lens import assess_scope_detailed


class _FakeModels:
    def __init__(self, payloads: List[dict]) -> None:
        self._payloads = list(payloads)

    def generate_content(self, *, model: str, contents: str, config: Any) -> Any:
        assert self._payloads, "Unexpected extra Gemini call"
        return SimpleNamespace(text=json.dumps(self._payloads.pop(0)), parsed=None)


def _mock_client(payloads: List[dict]) -> GeminiStructuredClient:
    return GeminiStructuredClient(
        api_key="test-key-refinements",
        model_name="gemini-3.5-flash-lite",
        max_retries=1,
        retry_backoff_seconds=0.0,
        sdk_client=SimpleNamespace(models=_FakeModels(payloads)),
        sleep_fn=lambda _: None,
    )


def _req(
    req_id: str,
    category: str,
    text: str,
    quote: str,
    *,
    status: str = "Confirmed",
    description: str | None = None,
) -> RequirementItem:
    start = text.index(quote)
    return RequirementItem(
        id=req_id,
        category=category,
        description=description or quote,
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
    )


# ---------------------------------------------------------------------------
# 1. Contextual dimension applicability
# ---------------------------------------------------------------------------


def test_irrelevant_dashboard_export_reporting_is_excluded_from_missing_readiness_blockers_and_questions() -> None:
    request_text = "Build an internal analytics dashboard showing monthly sales totals."
    client = _mock_client(
        [
            {
                "project_types": ["Dashboard & Analytics"],
                "is_hybrid": False,
                "components": [
                    {
                        "name": "Dashboard & Analytics",
                        "confidence": 0.95,
                        "supporting_quotes": ["internal analytics dashboard"],
                    }
                ],
                "classification_rationale": "Internal dashboard requested.",
            },
            {
                "requirements": [
                    {
                        "category": "features",
                        "description": "Internal analytics dashboard showing monthly sales totals.",
                        "status": "Confirmed",
                        "supporting_quotes": ["internal analytics dashboard showing monthly sales totals"],
                    }
                ],
                "potential_contradictions": [],
                "dimension_assessments": [],
            },
        ]
    )

    candidates = analyze_request_candidates(request_text, client=client)
    export_dim = next(d for d in candidates.applicable_dimensions if d.key == "export_reporting")
    assert export_dim.required is False

    # Excluded from Missing requirements.
    assert not any(r.category == "export_reporting" for r in candidates.requirements)

    guard = guard_evidence_bundle(request_text, candidates.requirements, components=candidates.components)
    conflicts = process_contradictions(request_text, guard.requirements)
    scope = assess_scope_detailed(
        candidates.applicable_dimensions,
        conflicts.requirements,
        conflicts.contradictions,
    )
    questions = generate_questions(
        conflicts.requirements,
        conflicts.contradictions,
        scope.critical_blockers,
    )

    # Excluded from readiness denominator, blockers, risks, and clarification questions.
    export_bd = next(b for b in scope.readiness.breakdown if b.dimension == "export_reporting")
    assert export_bd.applicable is False
    assert export_bd.weight == 0.0
    assert not any(b.category == "export_reporting" for b in scope.critical_blockers)
    assert not any(r.category == "export_reporting" for r in scope.risks)
    assert not any(q.category == "export_reporting" for q in questions)


def test_dashboard_export_reporting_activates_when_explicitly_requested() -> None:
    request_text = "Build an internal analytics dashboard with CSV export for monthly sales."
    dims = build_applicable_dimensions(["Dashboard & Analytics"])
    client = _mock_client(
        [
            {
                "requirements": [
                    {
                        "category": "features",
                        "description": "Display monthly sales with CSV export.",
                        "status": "Confirmed",
                        "supporting_quotes": ["CSV export for monthly sales"],
                    }
                ],
                "potential_contradictions": [],
            }
        ]
    )

    bundle = extract_requirements_bundle(request_text, dims, client=client)
    export_dim = next(d for d in bundle.effective_dimensions if d.key == "export_reporting")
    assert export_dim.required is True


def test_custom_dimension_and_non_applicable_assessment_are_honoured() -> None:
    request_text = "Build a medical device calibration portal compliant with FDA 21 CFR Part 11."
    dims = build_applicable_dimensions(["Software Development"])
    client = _mock_client(
        [
            {
                "requirements": [
                    {
                        "category": "regulatory_validation",
                        "description": "Portal must comply with FDA 21 CFR Part 11.",
                        "status": "Confirmed",
                        "supporting_quotes": ["compliant with FDA 21 CFR Part 11"],
                    }
                ],
                "potential_contradictions": [],
                "dimension_assessments": [
                    {
                        "key": "revision_limits",
                        "applicable": False,
                        "required": False,
                        "reason": "Internal compliance tool without creative design revision cycles.",
                    },
                    {
                        "key": "regulatory_validation",
                        "label": "Regulatory Validation",
                        "applicable": True,
                        "required": True,
                        "reason": "Explicitly required by FDA 21 CFR Part 11 reference.",
                    },
                ],
            }
        ]
    )

    bundle = extract_requirements_bundle(request_text, dims, client=client)
    dim_map = {d.key: d for d in bundle.effective_dimensions}
    assert "regulatory_validation" in dim_map
    assert dim_map["regulatory_validation"].required is True
    assert dim_map["revision_limits"].required is False
    assert any(r.category == "regulatory_validation" and r.status == "Confirmed" for r in bundle.requirements)
    assert not any(r.category == "revision_limits" for r in bundle.requirements)


# ---------------------------------------------------------------------------
# 2. Atomic requirement extraction
# ---------------------------------------------------------------------------


def test_compound_modern_and_desktop_mobile_requirement_is_split_atomically() -> None:
    request_text = "The website should look modern and work on desktop and mobile."
    dims = build_applicable_dimensions(["Website Development"])
    prompt = build_extraction_prompt(request_text, dims)
    assert "look modern and work on desktop and mobile" in EXTRACTION_SYSTEM_INSTRUCTION.lower()
    assert "atomic" in prompt.lower()

    client = _mock_client(
        [
            {
                "requirements": [
                    {
                        "category": "constraints",
                        "description": "The website should look modern and work on desktop and mobile.",
                        "status": "Unclear",
                        "supporting_quotes": ["look modern and work on desktop and mobile"],
                        "ambiguity_reason": "Modern is subjective.",
                    }
                ],
                "potential_contradictions": [],
            }
        ]
    )

    bundle = extract_requirements_bundle(request_text, dims, client=client)
    modern = next(r for r in bundle.requirements if "modern" in r.description.lower())
    platform = next(r for r in bundle.requirements if "desktop and mobile" in r.description.lower())

    assert modern.status == "Unclear"
    assert modern.evidence[0].quote == "look modern"
    assert request_text[modern.evidence[0].start_char : modern.evidence[0].end_char] == "look modern"

    assert platform.status == "Confirmed"
    assert platform.evidence[0].quote == "work on desktop and mobile"
    assert request_text[platform.evidence[0].start_char : platform.evidence[0].end_char] == "work on desktop and mobile"


# ---------------------------------------------------------------------------
# 3. Cross-category semantic coverage
# ---------------------------------------------------------------------------


def test_cross_category_evidence_prevents_false_missing_classifications() -> None:
    request_text = (
        "Build a ceramics storefront with a home page, pricing page, and contact page, "
        "plus Stripe checkout, stock level updates, and monthly sales totals in an admin dashboard. "
        "Client will provide product photos."
    )
    dims = build_applicable_dimensions(["E-Commerce", "Dashboard & Analytics"])
    client = _mock_client(
        [
            {
                "requirements": [
                    {
                        "category": "features",
                        "description": "Storefront with home page, pricing page, and contact page.",
                        "status": "Confirmed",
                        "supporting_quotes": ["home page, pricing page, and contact page"],
                    },
                    {
                        "category": "features",
                        "description": "Accept payments through Stripe checkout.",
                        "status": "Confirmed",
                        "supporting_quotes": ["Stripe checkout"],
                    },
                    {
                        "category": "features",
                        "description": "Update stock levels and view monthly sales totals.",
                        "status": "Confirmed",
                        "supporting_quotes": ["stock level updates, and monthly sales totals"],
                    },
                    {
                        "category": "dependencies",
                        "description": "Client will provide product photos.",
                        "status": "Confirmed",
                        "supporting_quotes": ["Client will provide product photos"],
                    },
                ],
                "potential_contradictions": [],
            }
        ]
    )

    bundle = extract_requirements_bundle(request_text, dims, client=client)
    by_cat: dict[str, list[RequirementItem]] = {}
    for req in bundle.requirements:
        by_cat.setdefault(req.category, []).append(req)

    # None of these should be falsely declared wholly Missing OR falsely declared wholly Confirmed.
    for covered_dim in (
        "payment_tax_checkout",
        "content_assets",
        "responsibilities",
        "catalog_inventory",
        "metrics_kpis",
        "scope",
    ):
        assert covered_dim in by_cat
        assert all(r.status != "Missing" for r in by_cat[covered_dim]), f"{covered_dim} falsely marked Missing"
        partial = by_cat[covered_dim][0]
        assert partial.status == "Unclear"
        assert len(partial.evidence) >= 1
        assert "partially covered" in partial.description.lower()
        for ev in partial.evidence:
            assert request_text[ev.start_char : ev.end_char] == ev.quote


# ---------------------------------------------------------------------------
# 4. Contextual contradiction detection vs. conditional timelines
# ---------------------------------------------------------------------------


def test_conditional_timeline_extension_is_not_flagged_as_hard_contradiction() -> None:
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

    # Deterministic check must NOT emit a hard Critical contradiction.
    result = process_contradictions(text, [r1, r2])
    assert result.contradictions == []

    # Even if AI emits a candidate contradiction, conditional phrasing downgrades it to Unresolved Candidate.
    ai_con = ContradictionItem(
        id="CON-001",
        requirement_ids=["REQ-001", "REQ-002"],
        description="Launch mentions 3 weeks and 8 weeks.",
        severity="Critical",
        evidence=[r1.evidence[0], r2.evidence[0]],
        verified=False,
    )
    result_with_ai = process_contradictions(text, [r1, r2], candidate_contradictions=[ai_con])
    assert result_with_ai.contradictions == []
    assert len(result_with_ai.unresolved_contradictions) == 1
    assert "conditional extension" in result_with_ai.unresolved_contradictions[0].reason.lower()
    assert result_with_ai.unresolved_contradictions[0].severity == "Medium"
    assert all(r.status == "Unclear" for r in result_with_ai.requirements)


def test_genuine_incompatible_timeline_contradiction_remains_critical_and_unresolved() -> None:
    text = (
        "The entire project must be delivered within 3 weeks.\n"
        "The entire project must be delivered within 8 weeks."
    )
    r1 = _req("REQ-001", "timeline", text, "The entire project must be delivered within 3 weeks.")
    r2 = _req("REQ-002", "timeline", text, "The entire project must be delivered within 8 weeks.")

    result = process_contradictions(text, [r1, r2])
    assert len(result.contradictions) == 1
    assert result.contradictions[0].severity == "Critical"
    assert result.contradictions[0].verified is True
    assert all(r.status == "Unclear" for r in result.requirements)


# ---------------------------------------------------------------------------
# 5. Preserve partially specified information & 6. Evidence safety
# ---------------------------------------------------------------------------


def test_approximate_flexible_budget_is_retained_as_evidence_without_becoming_fixed_commitment() -> None:
    text = "Build a ceramics storefront. Budget is roughly $8,000 and flexible."
    r_obj = _req("REQ-001", "objectives", text, "Build a ceramics storefront.")
    r_budget = _req(
        "REQ-002",
        "budget",
        text,
        "Budget is roughly $8,000 and flexible.",
        status="Unclear",
        description="Approximate budget stated as roughly $8,000 and flexible; final budget cap unresolved.",
    )
    r_budget = r_budget.model_copy(
        update={"clarification_needed": "Confirm the final fixed budget cap, currency, and fee exclusions."}
    )

    questions = generate_questions([r_obj, r_budget], [], [])
    brief, deliverables, pending = build_brief_and_checklists([r_obj, r_budget], questions)

    # Unresolved budget field MUST remain "To be confirmed" (never converted to fixed cap).
    assert brief.budget.status == "To be confirmed"
    assert brief.budget.value == UNRESOLVED_TEXT
    assert brief.budget.requirement_ids == ["REQ-002"]

    # Approximate $8,000 MUST be retained in pending_decisions and written_scope_confirmation draft.
    budget_pending = next(p for p in pending if p.category == "budget")
    assert "$8,000" in budget_pending.reason
    assert "$8,000" in brief.written_scope_confirmation.value
    assert "not a fixed commitment" in brief.written_scope_confirmation.value.lower()

    # Never enters confirmed deliverables.
    assert [d.requirement_ids for d in deliverables] == [["REQ-001"]]

    # Full AnalyzeResponse validation stays satisfied.
    resp = AnalyzeResponse(
        original_request_text=text,
        project_types=["E-Commerce"],
        is_hybrid=False,
        components=[],
        applicable_dimensions=build_applicable_dimensions(["E-Commerce"]),
        requirements=[r_obj, r_budget],
        contradictions=[],
        readiness=assess_scope_detailed(
            build_applicable_dimensions(["E-Commerce"]), [r_obj, r_budget], []
        ).readiness,
        critical_blockers=[],
        risks=[],
        prioritised_questions=questions,
        structured_brief=brief,
        confirmed_deliverables=deliverables,
        pending_decisions=pending,
        provenance={
            "analysis_id": "test-001",
            "generated_at": "2026-12-30T14:00:00Z",
            "model_version": "test-mock",
            "original_request_sha256": "0" * 64,
        },
    )
    assert resp.requirements[1].verification.semantic_verified is False
    assert resp.requirements[1].verification.quote_matched_exactly is True
