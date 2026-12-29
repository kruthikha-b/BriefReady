"""EvidenceGuard interface stub (Owner: Charitha).

Verifies exact source quotations against original_request_text.
Remember: exact quotation matching is NOT proof of semantic correctness.
"""

from typing import List

from app.schemas import RequirementItem


def verify_evidence(original_request_text: str, requirements: List[RequirementItem]) -> List[RequirementItem]:
    """Verify quotation spans and set verification flags without inventing evidence."""
    raise NotImplementedError("EvidenceGuard is not implemented yet (Owner: Charitha).")
