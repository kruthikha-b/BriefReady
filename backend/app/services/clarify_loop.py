"""ClarifyLoop interface stub (Owner: Sulakshana)."""

from typing import List

from app.schemas import ClarificationQuestion, ContradictionItem, CriticalBlocker, RequirementItem


def generate_questions(
    requirements: List[RequirementItem],
    contradictions: List[ContradictionItem],
    critical_blockers: List[CriticalBlocker],
) -> List[ClarificationQuestion]:
    """Generate prioritised clarification questions without inventing facts."""
    raise NotImplementedError("ClarifyLoop is not implemented yet (Owner: Sulakshana).")
