from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "BriefReady API"
    assert payload["version"] == "0.1.0"
    assert "environment" in payload
    assert "timestamp" in payload


def test_analyze_endpoint_returns_not_implemented() -> None:
    response = client.post(
        "/api/analyze",
        json={"request_text": "Build a simple booking web app for our studio."},
    )
    assert response.status_code == 501
    assert "not yet implemented" in response.json()["detail"].lower()


def test_analyze_endpoint_rejects_blank_request() -> None:
    response = client.post("/api/analyze", json={"request_text": "   \n\t  "})
    assert response.status_code == 422


def test_analyze_endpoint_rejects_oversized_request() -> None:
    response = client.post("/api/analyze", json={"request_text": "a" * 20001})
    assert response.status_code == 413
