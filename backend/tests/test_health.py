from fastapi.testclient import TestClient

from app.ai.schemas import CandidateAnalysisResult
from app.main import app
from app.routes.analyze import get_candidate_analyzer
from app.schemas import AnalyzeResponse, ApplicableDimension, RequirementItem, UNRESOLVED_TEXT

client = TestClient(app)


def _stub_candidates(text: str) -> CandidateAnalysisResult:
    return CandidateAnalysisResult(
        project_types=["Website Development"],
        is_hybrid=False,
        components=[],
        applicable_dimensions=[
            ApplicableDimension(key="objectives", label="Objectives", required=True, reason="Core goal.")
        ],
        requirements=[
            RequirementItem(
                id="REQ-001",
                category="objectives",
                description="Missing objective.",
                status="Missing",
                evidence=[],
            )
        ],
        potential_contradictions=[],
        model_name="test-stub",
    )


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "BriefReady API"
    assert payload["version"] == "0.1.0"
    assert "environment" in payload
    assert "timestamp" in payload


def test_analyze_endpoint_returns_valid_200_response() -> None:
    request_text = "Build a simple booking web app for our studio."
    app.dependency_overrides[get_candidate_analyzer] = lambda: _stub_candidates
    try:
        response = client.post(
            "/api/analyze",
            json={"request_text": request_text},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    parsed = AnalyzeResponse.model_validate(response.json())
    assert parsed.original_request_text == request_text
    assert parsed.confirmed_deliverables == []
    assert parsed.structured_brief.objectives.value == UNRESOLVED_TEXT
    assert parsed.structured_brief.objectives.status == "To be confirmed"
    assert len(parsed.prioritised_questions) > 0
    assert parsed.readiness.score == 0.0
    assert parsed.readiness.reasoning


def test_analyze_endpoint_rejects_blank_request() -> None:
    response = client.post("/api/analyze", json={"request_text": "   \n\t  "})
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_analyze_endpoint_rejects_oversized_request() -> None:
    response = client.post("/api/analyze", json={"request_text": "a" * 20001})
    assert response.status_code == 413
    assert response.json()["code"] == "REQUEST_TOO_LARGE"
