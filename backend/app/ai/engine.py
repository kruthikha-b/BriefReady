"""AI engine interface stub (Owner: Kruthikha).

This module will wrap Google Gemini API calls server-side using GEMINI_API_KEY
from app.config. Do not implement feature logic in the project foundation.
"""

from typing import List, Tuple

from app.schemas import ApplicableDimension, ProjectComponent, RequirementItem


def classify_project(request_text: str) -> Tuple[List[str], bool, List[ProjectComponent], List[ApplicableDimension]]:
    """Classify project type(s), detect hybrid scope, and select applicable dimensions."""
    raise NotImplementedError("Project classification is not implemented yet (Owner: Kruthikha).")


def extract_requirements(
    request_text: str,
    applicable_dimensions: List[ApplicableDimension],
) -> List[RequirementItem]:
    """Extract Confirmed, Unclear, and Missing requirements with source quotations."""
    raise NotImplementedError("Requirement extraction is not implemented yet (Owner: Kruthikha).")
