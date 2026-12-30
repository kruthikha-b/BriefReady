"""Integration tests for POST /api/analyze orchestration, error handling, and security."""

import hashlib
from typing import List, Tuple

from fastapi.testclient import TestClient

from app.ai.errors import AIConfigurationError, AIProviderError, AIValidationError
from app.ai.schemas import (
    CandidateAnalysisResult,
    UnresolvedContradictionCandidate,
    UnsupportedCandidateDiagnostic,
)
from app.main import create_app
from app.routes.analyze import (
    get_brief_builder,
    get_candidate_analyzer,
    get_question_generator,
)
from app.schemas import (
    AnalyzeResponse,
    ApplicableDimension,
    BriefSection,
    ClarificationQuestion,
    ContradictionItem,
    CriticalBlocker,
    DeliverableItem,
    EvidenceQuote,
    PendingDecisionItem,
    ProjectComponent,
    RequirementItem,
    StructuredBrief,
    UNRESOLVED_TEXT,
    VerificationFlags,
)


def _quote(text: str, phrase: str) -> EvidenceQuote:
    start = text.index(phrase)
    return EvidenceQuote(
        quote=phrase,
        start_char=start,
        end_char=start + len(phrase),
        line_number=text[:start].count("\n") + 1,
    )


def _fake_questions(
    requirements: List[RequirementItem],
    contradictions: List[ContradictionItem],
    blockers: List[CriticalBlocker],
) -> List[ClarificationQuestion]:
    questions: List[ClarificationQuestion] = []
    for idx, con in enumerate(contradictions, start=1):
        questions.append(
            ClarificationQuestion(
                id=f"Q-{idx:03d}",
                priority="Critical",
                category="timeline",
                question="Which launch timeline is final: 3 weeks or 8 weeks?",
                reason=f"Resolves {con.id}",
                requirement_ids=con.requirement_ids,
            )
        )
    return questions


def _fake_brief_builder(
    requirements: List[RequirementItem],
    questions: List[ClarificationQuestion],
) -> Tuple[StructuredBrief, List[DeliverableItem], List[PendingDecisionItem]]:
    confirmed = [r for r in requirements if r.status == "Confirmed"]
    deliverables = [
        DeliverableItem(
            id=f"DEL-{idx:03d}",
            title=r.category.replace("_", " ").title(),
            description=r.description,
            requirement_ids=[r.id],
        )
        for idx, r in enumerate(confirmed, start=1)
    ]
    pending = [
        PendingDecisionItem(
            id=f"PND-{idx:03d}",
            title=r.category.replace("_", " ").title(),
            category=r.category,
            reason=r.clarification_needed or "Pending client clarification.",
            requirement_ids=[r.id],
            status="Missing" if r.status == "Missing" else "Unclear",
            question_id=questions[0].id if questions and r.category == "timeline" else None,
        )
        for idx, r in enumerate(requirements, start=1)
        if r.status != "Confirmed"
    ]
    brief = StructuredBrief(
        objectives=BriefSection(
            value="Build mobile app with simple interest calculator." if confirmed else UNRESOLVED_TEXT,
            status="Confirmed" if confirmed else "To be confirmed",
            requirement_ids=[r.id for r in confirmed if r.category == "features"],
        ),
        scope=BriefSection(),
        features=BriefSection(
            value="Simple interest calculator." if confirmed else UNRESOLVED_TEXT,
            status="Confirmed" if confirmed else "To be confirmed",
            requirement_ids=[r.id for r in confirmed if r.category == "features"],
        ),
        constraints=BriefSection(),
        budget=BriefSection(),
        timeline=BriefSection(),  # conflicting timeline MUST remain "To be confirmed"
        responsibilities=BriefSection(),
        dependencies=BriefSection(),
        acceptance_criteria=BriefSection(),
        exclusions=BriefSection(),
        revision_limits=BriefSection(),
        written_scope_confirmation=BriefSection(),
    )
    return brief, deliverables, pending


def _make_sample_candidate_result(text: str) -> CandidateAnalysisResult:
    dims = [
        ApplicableDimension(key="features", label="Features", required=True, reason="Core features."),
        ApplicableDimension(key="timeline", label="Timeline", required=True, reason="Schedule."),
        ApplicableDimension(key="budget", label="Budget", required=True, reason="Budget cap."),
        ApplicableDimension(key="written_scope_confirmation", label="Written Scope Confirmation", required=True, reason="Sign-off."),
    ]
    r1 = RequirementItem(
        id="REQ-001",
        category="features",
        description="Build a simple interest calculator.",
        status="Confirmed",
        evidence=[_quote(text, "simple interest calculator")],
        verification=VerificationFlags(quote_matched_exactly=False, semantic_verified=False),
    )
    r2 = RequirementItem(
        id="REQ-002",
        category="timeline",
        description="Deliver within 3 weeks.",
        status="Confirmed",
        evidence=[_quote(text, "within 3 weeks")],
        verification=VerificationFlags(quote_matched_exactly=False, semantic_verified=False),
    )
    r3 = RequirementItem(
        id="REQ-003",
        category="timeline",
        description="Deliver within 8 weeks.",
        status="Confirmed",
        evidence=[_quote(text, "within 8 weeks")],
        verification=VerificationFlags(quote_matched_exactly=False, semantic_verified=False),
    )
    r4 = RequirementItem(
        id="REQ-004",
        category="budget",
        description="No budget specified.",
        status="Missing",
        evidence=[],
    )
    return CandidateAnalysisResult(
        project_types=["Mobile Application"],
        is_hybrid=False,
        components=[
            ProjectComponent(
                id="COMP-01",
                name="Mobile Application",
                confidence=0.95,
                evidence=[_quote(text, "mobile app")],
            )
        ],
        applicable_dimensions=dims,
        requirements=[r1, r2, r3, r4],
        potential_contradictions=[
            ContradictionItem(
                id="CON-001",
                requirement_ids=["REQ-002", "REQ-003"],
                description="Conflicting 3-week vs 8-week deadlines.",
                severity="Critical",
                evidence=[_quote(text, "within 3 weeks"), _quote(text, "within 8 weeks")],
                verified=False,
                resolution_status="Needs Client Review",
            )
        ],
        unresolved_contradictions=[
            UnresolvedContradictionCandidate(
                id="CON-U001",
                description="Unlinked candidate conflict note.",
                severity="Low",
                requirement_categories=["budget"],
                linked_requirement_ids=[],
                evidence=[],
                unmatched_quotes=["unlimited budget"],
                reason="Quote not matched verbatim.",
            )
        ],
        unsupported_candidates=[
            UnsupportedCandidateDiagnostic(
                id="DIAG-001",
                category="features",
                description="Hallucinated push notifications.",
                original_status="Confirmed",
                cited_quotes=["send push notifications"],
                reason="Quote not present in client request.",
            )
        ],
        model_name="gemini-3.5-flash-lite",
        requirement_components={"REQ-001": ["Mobile Application"]},
    )


def test_full_pipeline_orchestration_with_test_doubles_for_sulakshana_stubs() -> None:
    app = create_app()
    request_text = (
        "Build a mobile app with a simple interest calculator.\n"
        "The project must be delivered within 3 weeks.\n"
        "The project must be delivered within 8 weeks."
    )
    app.dependency_overrides[get_candidate_analyzer] = lambda: _make_sample_candidate_result
    app.dependency_overrides[get_question_generator] = lambda: _fake_questions
    app.dependency_overrides[get_brief_builder] = lambda: _fake_brief_builder

    client = TestClient(app)
    resp = client.post("/api/analyze", json={"request_text": request_text, "client_label": "Demo"})
    assert resp.status_code == 200

    data = AnalyzeResponse.model_validate(resp.json())
    assert data.original_request_text == request_text
    assert data.provenance.original_request_sha256 == hashlib.sha256(request_text.encode("utf-8")).hexdigest()
    assert data.provenance.model_version == "gemini-3.5-flash-lite"
    assert data.provenance.input_treated_as_untrusted is True
    assert data.metadata["storage_mode"] == "stateless"
    assert data.metadata["client_label"] == "Demo"

    # EvidenceGuard verified exact quotes without claiming semantic verification.
    req_by_id = {r.id: r for r in data.requirements}
    assert req_by_id["REQ-001"].verification.quote_matched_exactly is True
    assert req_by_id["REQ-001"].verification.semantic_verified is False

    # Contradiction processing reclassified conflicting Confirmed timelines to Unclear.
    assert req_by_id["REQ-002"].status == "Unclear"
    assert req_by_id["REQ-003"].status == "Unclear"
    assert data.structured_brief.timeline.value == UNRESOLVED_TEXT
    assert data.structured_brief.timeline.status == "To be confirmed"
    assert all(d.requirement_ids == ["REQ-001"] for d in data.confirmed_deliverables)

    # Unsupported candidates & unresolved contradictions are NOT silently discarded.
    assert len(data.unsupported_candidates) == 1
    assert data.unsupported_candidates[0].id == "DIAG-001"
    assert len(data.unresolved_contradictions) == 1
    assert data.unresolved_contradictions[0].id == "CON-U001"
    assert data.requirement_components == {"REQ-001": ["Mobile Application"]}

    # ScopeLens excluded conflicting timeline & missing budget from resolved weight.
    # features (2.0) / (features 2.0 + timeline 1.5 + budget 1.5) = 40.0%
    # features (w=2.0) has 1 Confirmed + 1 unsupported diagnostic (DIAG-001) -> 50% (1.0/5.0 = 20.0%)
    assert data.readiness.score == 20.0
    assert data.readiness.reasoning
    assert len(data.critical_blockers) >= 2


def test_integrated_pipeline_runs_real_clarify_loop_and_brief_builder() -> None:
    app = create_app()
    request_text = (
        "Build a mobile app with a simple interest calculator. "
        "Deliver within 3 weeks. Deliver within 8 weeks."
    )
    app.dependency_overrides[get_candidate_analyzer] = lambda: _make_sample_candidate_result

    client = TestClient(app)
    resp = client.post(
        "/api/analyze",
        json={"request_text": request_text, "client_label": "Integration"},
    )
    assert resp.status_code == 200

    data = AnalyzeResponse.model_validate(resp.json())
    assert data.original_request_text == request_text
    assert data.provenance.original_request_sha256 == hashlib.sha256(request_text.encode("utf-8")).hexdigest()
    assert data.provenance.model_version == "gemini-3.5-flash-lite"
    assert data.metadata["storage_mode"] == "stateless"
    assert data.metadata["client_label"] == "Integration"

    # EvidenceGuard verified exact quotes without asserting semantic proof.
    req_by_id = {r.id: r for r in data.requirements}
    assert req_by_id["REQ-001"].status == "Confirmed"
    assert req_by_id["REQ-001"].verification.quote_matched_exactly is True
    assert req_by_id["REQ-001"].verification.semantic_verified is False

    # Contradiction processing validated CON-001 and downgraded conflicting timelines.
    assert len(data.contradictions) == 1
    assert data.contradictions[0].verified is True
    assert req_by_id["REQ-002"].status == "Unclear"
    assert req_by_id["REQ-003"].status == "Unclear"

    # ScopeLens computed a real readiness assessment and blockers independently.
    # features (w=2.0) has 1 Confirmed + 1 unsupported diagnostic (DIAG-001) -> 50% (1.0/5.0 = 20.0%)
    assert data.readiness.score == 20.0
    assert data.readiness.level == "Not Ready"
    assert data.readiness.reasoning
    assert len(data.critical_blockers) >= 2

    # Real ClarifyLoop produced prioritised follow-up questions covering the conflict and missing budget.
    assert len(data.prioritised_questions) > 0
    assert any(q.priority == "Critical" for q in data.prioritised_questions)
    assert any("timeline" in q.category for q in data.prioritised_questions)

    # Real BriefBuilder produced a valid 12-section brief keeping unresolved/conflicting fields TBC.
    assert data.structured_brief.timeline.value == UNRESOLVED_TEXT
    assert data.structured_brief.timeline.status == "To be confirmed"
    assert data.structured_brief.budget.value == UNRESOLVED_TEXT
    assert data.structured_brief.budget.status == "To be confirmed"
    assert data.structured_brief.features.status == "Confirmed"

    # Only verified, non-conflicting Confirmed requirements become confirmed deliverables.
    assert len(data.confirmed_deliverables) == 1
    assert data.confirmed_deliverables[0].requirement_ids == ["REQ-001"]
    assert all(
        "push notifications" not in d.description.lower()
        for d in data.confirmed_deliverables
    )

    # Unsupported extraction failures and unresolved contradictions remain preserved for review.
    assert len(data.unsupported_candidates) == 1
    assert data.unsupported_candidates[0].id == "DIAG-001"
    assert data.unsupported_candidates[0].promoted_to_confirmed is False
    assert len(data.unresolved_contradictions) == 1
    assert data.unresolved_contradictions[0].id == "CON-U001"
    assert len(data.pending_decisions) >= 3



def test_ai_provider_validation_and_config_errors_map_to_sanitized_envelopes() -> None:
    cases = [
        (AIConfigurationError("GEMINI_API_KEY missing"), 503, "AI_CONFIGURATION_ERROR"),
        (
            AIProviderError(
                "The AI analysis service is temporarily unavailable due to high demand or a network timeout. Please try again in a moment.",
                status_code=503,
                is_transient=True,
            ),
            503,
            "AI_SERVICE_UNAVAILABLE",
        ),
        (AIValidationError("Malformed structured JSON"), 502, "AI_VALIDATION_ERROR"),
        (AIProviderError("Upstream failure"), 502, "AI_PROVIDER_ERROR"),
        (RuntimeError("Sensitive boom"), 500, "INTERNAL_SERVER_ERROR"),
    ]
    for exc, expected_status, expected_code in cases:
        app = create_app()

        def _raise(_: str, err: Exception = exc) -> CandidateAnalysisResult:
            raise err

        app.dependency_overrides[get_candidate_analyzer] = lambda fn=_raise: fn
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post("/api/analyze", json={"request_text": "Need a booking site."})
        assert resp.status_code == expected_status
        body = resp.json()
        assert body["code"] == expected_code
        assert "Sensitive boom" not in body["detail"]


def test_request_validation_extra_fields_and_cors_headers() -> None:
    app = create_app()
    client = TestClient(app)

    # Extra unknown field forbidden
    resp = client.post("/api/analyze", json={"request_text": "Hello", "unexpected": True})
    assert resp.status_code == 422
    assert resp.json()["code"] == "VALIDATION_ERROR"

    # CORS allowed origin
    cors_resp = client.options(
        "/api/analyze",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert cors_resp.status_code == 200
    assert cors_resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_error_sanitizer_redacts_api_key_and_db_url_patterns() -> None:
    app = create_app()
    fake_key = "AIzaSyExampleFakeKeyForRedactionTest123456"
    fake_db = "postgresql+psycopg://admin:supersecret@db.internal:5432/briefready"

    def _leak(_: str) -> CandidateAnalysisResult:
        raise AIProviderError(f"Failed calling key={fake_key} and db={fake_db}")

    app.dependency_overrides[get_candidate_analyzer] = lambda: _leak
    client = TestClient(app)
    resp = client.post("/api/analyze", json={"request_text": "Need a booking site."})
    assert resp.status_code == 502
    detail = resp.json()["detail"]
    assert fake_key not in detail
    assert "supersecret" not in detail
    assert "[REDACTED]" in detail


def test_pipeline_recovers_from_13_empty_descriptions_via_real_engine_normalization() -> None:
    import json
    from types import SimpleNamespace

    from app.ai import GeminiStructuredClient, analyze_request_candidates

    request_text = (
        "We need an online storefront for our handmade ceramics shop so customers can "
        "browse products, filter by category, and pay with Stripe checkout.\n"
        "We also need an internal web dashboard where our team can update stock levels "
        "and view monthly sales totals.\n"
        "It must look clean and modern, and feel fast on mobile."
    )

    responses = [
        SimpleNamespace(
            text=json.dumps(
                {
                    "project_types": ["E-Commerce", "Dashboard & Analytics"],
                    "is_hybrid": True,
                    "components": [
                        {
                            "name": "E-Commerce",
                            "confidence": 0.95,
                            "supporting_quotes": ["online storefront for our handmade ceramics shop"],
                        },
                        {
                            "name": "Dashboard & Analytics",
                            "confidence": 0.92,
                            "supporting_quotes": ["internal web dashboard"],
                        },
                    ],
                }
            ),
            parsed=None,
        ),
        SimpleNamespace(
            text=json.dumps(
                {
                    "requirements": [
                        {
                            "category": "features",
                            "description": "Online storefront with browsing, category filtering, and Stripe checkout.",
                            "status": "Confirmed",
                            "supporting_quotes": ["browse products, filter by category, and pay with Stripe checkout"],
                        },
                        {
                            "category": "features",
                            "description": "Internal dashboard to update stock levels and view monthly sales totals.",
                            "status": "Confirmed",
                            "supporting_quotes": ["update stock levels and view monthly sales totals"],
                        },
                        *[
                            {
                                "category": "budget",
                                "description": "",
                                "status": "Missing",
                                "supporting_quotes": [],
                            }
                            for _ in range(13)
                        ],
                    ],
                    "potential_contradictions": [],
                }
            ),
            parsed=None,
        ),
    ]

    class _FakeModels:
        def generate_content(self, **_: object) -> object:
            return responses.pop(0)

    mock_client = GeminiStructuredClient(
        api_key="test-key-not-real",
        model_name="gemini-3.5-flash-lite",
        sdk_client=SimpleNamespace(models=_FakeModels()),
        sleep_fn=lambda _: None,
    )

    app = create_app()
    app.dependency_overrides[get_candidate_analyzer] = (
        lambda: lambda text: analyze_request_candidates(text, client=mock_client)
    )
    client = TestClient(app)
    resp = client.post("/api/analyze", json={"request_text": request_text})
    assert resp.status_code == 200

    data = AnalyzeResponse.model_validate(resp.json())
    assert data.is_hybrid is True
    assert len(data.confirmed_deliverables) == 2
    assert len(data.unsupported_candidates) == 13
    assert all(d.diagnostic_type == "invalid_empty_description" for d in data.unsupported_candidates)
    assert all(d.promoted_to_confirmed is False for d in data.unsupported_candidates)
    assert data.structured_brief.budget.value == UNRESOLVED_TEXT
    assert data.structured_brief.budget.status == "To be confirmed"
    assert len(data.prioritised_questions) > 0
    assert data.readiness.reasoning


