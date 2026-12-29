import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schemas import AnalyzeResponse

MOCK_RESPONSE_PATH = Path(__file__).resolve().parents[2] / "docs" / "mock-response.json"


def _load_mock() -> dict:
    return json.loads(MOCK_RESPONSE_PATH.read_text(encoding="utf-8"))


def test_mock_response_matches_analyze_response_schema() -> None:
    parsed = AnalyzeResponse.model_validate(_load_mock())
    assert parsed.is_hybrid is True
    assert len(parsed.project_types) == 2
    assert len(parsed.confirmed_deliverables) > 0
    assert len(parsed.prioritised_questions) > 0


def test_confirmed_requirement_requires_evidence() -> None:
    data = _load_mock()
    bad = copy.deepcopy(data)
    bad["requirements"][0]["evidence"] = []
    with pytest.raises(ValidationError, match="must include at least one evidence quotation"):
        AnalyzeResponse.model_validate(bad)


def test_confirmed_deliverable_cannot_reference_missing_requirement() -> None:
    data = _load_mock()
    bad = copy.deepcopy(data)
    bad["confirmed_deliverables"][0]["requirement_ids"] = ["REQ-009"]  # Missing
    with pytest.raises(ValidationError, match="cannot reference requirement"):
        AnalyzeResponse.model_validate(bad)


def test_unresolved_brief_field_must_say_to_be_confirmed() -> None:
    data = _load_mock()
    bad = copy.deepcopy(data)
    bad["structured_brief"]["budget"]["value"] = "$8,000 fixed"
    bad["structured_brief"]["budget"]["status"] = "To be confirmed"
    with pytest.raises(ValidationError, match="To be confirmed"):
        AnalyzeResponse.model_validate(bad)


def test_exact_match_flag_rejects_mismatched_quote() -> None:
    data = _load_mock()
    bad = copy.deepcopy(data)
    bad["requirements"][0]["evidence"][0]["quote"] = "fabricated quote not in text"
    with pytest.raises(ValidationError, match="does not equal quote"):
        AnalyzeResponse.model_validate(bad)
