"""Regression tests for client-ready ClarifyLoop, individual deliverables,
objectives cross-coverage, partial payment coverage, and brief invariants."""

import json
from types import SimpleNamespace
from typing import Any, List

from app.ai import (
    GeminiStructuredClient,
    build_applicable_dimensions,
    extract_requirements_bundle,
)
from app.schemas import (
    UNRESOLVED_TEXT,
    EvidenceQuote,
    RequirementItem,
    VerificationFlags,
)
from app.services.brief_builder import build_brief_and_checklists
from app.services.clarify_loop import generate_questions


class _FakeModels:
    def __init__(self, payloads: List[dict]) -> None:
        self._payloads = list(payloads)

    def generate_content(self, *, model: str, contents: str, config: Any) -> Any:
        return SimpleNamespace(text=json.dumps(self._payloads.pop(0)), parsed=None)


def _mock_client(payloads: List[dict]) -> GeminiStructuredClient:
    return GeminiStructuredClient(
        api_key="test-key-client-ready",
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
    quote: str | None,
    *,
    status: str = "Confirmed",
    description: str | None = None,
    clarification: str | None = None,
) -> RequirementItem:
    evidence = []
    if status != "Missing" and quote:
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
        description=description or quote or f"Missing {category}.",
        status=status,  # type: ignore[arg-type]
        evidence=evidence,
        verification=VerificationFlags(
            quote_matched_exactly=bool(evidence),
            semantic_verified=False,
        ),
        clarification_needed=clarification,
    )


def test_stated_storefront_goal_prevents_missing_objectives_and_partial_payment() -> None:
    text = "Build an online storefront for handmade ceramics with Stripe checkout."
    dims = build_applicable_dimensions(["E-Commerce"])
    client = _mock_client(
        [
            {
                "requirements": [
                    {
                        "category": "features",
                        "description": "Online storefront for handmade ceramics with Stripe checkout.",
                        "status": "Confirmed",
                        "supporting_quotes": ["online storefront for handmade ceramics with Stripe checkout"],
                    }
                ],
                "potential_contradictions": [],
            }
        ]
    )

    bundle = extract_requirements_bundle(text, dims, client=client)
    obj = next(r for r in bundle.requirements if r.category == "objectives")
    pay = next(r for r in bundle.requirements if r.category == "payment_tax_checkout")

    # Objectives must NOT be marked wholly Missing when the project goal is stated,
    # and must NOT invent deeper unstated business objectives.
    assert obj.status == "Unclear"
    assert len(obj.evidence) == 1
    assert "partially covered" in obj.description.lower()

    # Stripe checkout does NOT settle all payment decisions (currency/tax/refunds still unresolved).
    assert pay.status == "Unclear"
    assert len(pay.evidence) == 1
    assert "partially covered" in pay.description.lower()


def test_contextual_natural_clarification_questions_without_awkward_templates() -> None:
    text = (
        "Build an online storefront for handmade ceramics with Stripe checkout "
        "and an internal dashboard to update stock levels and view monthly sales. "
        "Target launch is in 3 weeks, though we can take 8 weeks if checkout requires extra work. "
        "Budget is roughly $8,000 and flexible."
    )
    reqs = [
        _req("REQ-001", "features", text, "update stock levels and view monthly sales"),
        _req("REQ-002", "features", text, "online storefront for handmade ceramics with Stripe checkout"),
        _req(
            "REQ-003",
            "timeline",
            text,
            "Target launch is in 3 weeks, though we can take 8 weeks if checkout requires extra work",
            status="Unclear",
        ),
        _req(
            "REQ-004",
            "budget",
            text,
            "Budget is roughly $8,000 and flexible",
            status="Unclear",
        ),
        _req("REQ-005", "role_based_access", None, None, status="Missing", clarification="Clarify client expectations for User Roles & Data Access."),
        _req("REQ-006", "shipping_fulfillment", None, None, status="Missing"),
        _req("REQ-007", "acceptance_criteria", None, None, status="Missing"),
        _req("REQ-008", "scope", None, None, status="Missing", clarification="Clarify client expectations for Scope."),
    ]

    questions = generate_questions(reqs, [], [])
    texts = [q.question for q in questions]

    assert any("update inventory and view sales information" in t.lower() for t in texts)
    assert any("extending the timeline from 3 weeks to 8 weeks" in t.lower() for t in texts)
    assert any("shipping, local pickup, or both" in t.lower() for t in texts)
    assert any("approve the completed storefront" in t.lower() for t in texts)
    assert any("$8,000" in t for t in texts)

    for q in questions:
        assert "client expectations for" not in q.question.lower()
        assert "apply for which" not in q.question.lower()


def test_individual_deliverables_splitting_deduplication_and_no_non_deliverables() -> None:
    text = (
        "Online storefront so customers can browse products, filter by category, and pay with Stripe checkout. "
        "Internal dashboard where team can update stock levels and view monthly sales totals. "
        "Budget is roughly $8,000 and flexible. Site should look modern."
    )
    reqs = [
        _req(
            "REQ-001",
            "features",
            text,
            "Online storefront so customers can browse products, filter by category, and pay with Stripe checkout",
            description="Build an online storefront so customers can browse products, filter by category, and pay with Stripe checkout.",
        ),
        _req(
            "REQ-002",
            "features",
            text,
            "Internal dashboard where team can update stock levels and view monthly sales totals",
            description="Build an internal dashboard where team can update stock levels and view monthly sales totals.",
        ),
        # Duplicate confirmed requirement should not create duplicate deliverable.
        _req(
            "REQ-003",
            "features",
            text,
            "filter by category",
            description="Filter by category.",
        ),
        # Non-deliverable budget & vague aesthetic preference must never become confirmed deliverables.
        _req("REQ-004", "budget", text, "Budget is roughly $8,000 and flexible", status="Unclear"),
        _req("REQ-005", "constraints", text, "Site should look modern", status="Unclear"),
    ]

    brief, deliverables, pending = build_brief_and_checklists(reqs, [])
    titles = [d.title for d in deliverables]

    assert "Browse products" in titles
    assert "Filter by category" in titles
    assert "Pay with Stripe checkout" in titles
    assert "Update stock levels" in titles
    assert "View monthly sales totals" in titles
    assert len(titles) == len({t.lower() for t in titles})  # deduplicated
    assert not any("budget" in t.lower() or "8,000" in t or "modern" in t.lower() for t in titles)

    # Budget brief section remains strictly "To be confirmed" while pending & confirmation preserve $8,000.
    assert brief.budget.status == "To be confirmed"
    assert brief.budget.value == UNRESOLVED_TEXT
    assert any("$8,000" in p.reason for p in pending if p.category == "budget")
    assert "$8,000" in brief.written_scope_confirmation.value
