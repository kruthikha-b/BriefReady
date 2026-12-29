"""Brief and deliverables builder interface stub (Owner: Sulakshana).

Missing decisions and unsupported claims must never become confirmed deliverables.
Unresolved brief fields must say 'To be confirmed'.
"""

from typing import List, Tuple

from app.schemas import (
    ClarificationQuestion,
    DeliverableItem,
    PendingDecisionItem,
    RequirementItem,
    StructuredBrief,
)


def build_brief_and_checklists(
    requirements: List[RequirementItem],
    questions: List[ClarificationQuestion],
) -> Tuple[StructuredBrief, List[DeliverableItem], List[PendingDecisionItem]]:
    """Build structured 12-section brief, confirmed deliverables, and pending decisions."""
    raise NotImplementedError("Brief builder is not implemented yet (Owner: Sulakshana).")
