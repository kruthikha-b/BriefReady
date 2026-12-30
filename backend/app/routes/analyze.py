import hashlib
import logging
from datetime import datetime, timezone
from typing import Callable, List, Tuple
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status

from app.ai import CandidateAnalysisResult, analyze_request_candidates
from app.config import Settings, get_settings
from app.schemas import (
    AnalysisProvenance,
    AnalyzeRequest,
    AnalyzeResponse,
    ClarificationQuestion,
    ContradictionItem,
    CriticalBlocker,
    DeliverableItem,
    ErrorResponse,
    PendingDecisionItem,
    RequirementItem,
    StructuredBrief,
)
from app.services import brief_builder, clarify_loop
from app.services.contradiction_checker import process_contradictions
from app.services.evidence_guard import guard_evidence_bundle
from app.services.scope_lens import assess_scope_detailed

logger = logging.getLogger(__name__)

router = APIRouter(tags=["analysis"])

CandidateAnalyzerFn = Callable[[str], CandidateAnalysisResult]
QuestionGeneratorFn = Callable[
    [List[RequirementItem], List[ContradictionItem], List[CriticalBlocker]],
    List[ClarificationQuestion],
]
BriefBuilderFn = Callable[
    [List[RequirementItem], List[ClarificationQuestion]],
    Tuple[StructuredBrief, List[DeliverableItem], List[PendingDecisionItem]],
]


def get_candidate_analyzer() -> CandidateAnalyzerFn:
    """Dependency provider for Stage-1 AI candidate analysis (Owner: Kruthikha)."""
    return analyze_request_candidates


def get_question_generator() -> QuestionGeneratorFn:
    """Dependency provider for ClarifyLoop (Owner: Sulakshana)."""
    return clarify_loop.generate_questions


def get_brief_builder() -> BriefBuilderFn:
    """Dependency provider for BriefBuilder (Owner: Sulakshana)."""
    return brief_builder.build_brief_and_checklists


def _build_metadata(
    *,
    stage_status: str,
    unsupported_count: int,
    unresolved_conflict_count: int,
    reclassified_count: int,
    guard_downgraded_count: int,
    guard_flagged_count: int,
    component_mapping_count: int,
    unresolved_decision_count: int,
    client_label: str | None,
) -> dict[str, str]:
    metadata: dict[str, str] = {
        "pipeline_stage": stage_status,
        "unsupported_candidates_count": str(unsupported_count),
        "unresolved_contradictions_count": str(unresolved_conflict_count),
        "reclassified_conflicts_count": str(reclassified_count),
        "evidence_downgraded_count": str(guard_downgraded_count),
        "evidence_flagged_count": str(guard_flagged_count),
        "requirement_components_mapped": str(component_mapping_count),
        "scope_lens_unresolved_decisions_count": str(unresolved_decision_count),
        "storage_mode": "stateless",
    }
    if client_label:
        metadata["client_label"] = client_label
    return metadata


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    responses={
        status.HTTP_413_CONTENT_TOO_LARGE: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_501_NOT_IMPLEMENTED: {"model": ErrorResponse},
        status.HTTP_502_BAD_GATEWAY: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Analyze a client request into an evidence-backed project brief",
)
def analyze_request(
    payload: AnalyzeRequest,
    settings: Settings = Depends(get_settings),
    candidate_analyzer: CandidateAnalyzerFn = Depends(get_candidate_analyzer),
    question_generator: QuestionGeneratorFn = Depends(get_question_generator),
    brief_builder_fn: BriefBuilderFn = Depends(get_brief_builder),
) -> AnalyzeResponse:
    """Run the BriefReady requirement analysis pipeline.

    Pipeline:
        AI candidate analysis (Kruthikha)
        -> EvidenceGuard (Charitha)
        -> Contradiction processing (Charitha)
        -> ScopeLens readiness assessment (Charitha)
        -> ClarifyLoop (Sulakshana)
        -> BriefBuilder (Sulakshana)
        -> Validated AnalyzeResponse

    Security note: payload.request_text is never logged and is treated strictly
    as untrusted data. Downstream NotImplementedError surfaces honestly as 501;
    mock data is never returned as genuine analysis.
    """
    original_request_text = payload.request_text
    if len(original_request_text) > settings.max_request_chars:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"request_text exceeds maximum allowed length of {settings.max_request_chars} characters.",
        )

    logger.info("Starting analysis request (chars=%d)", len(original_request_text))

    # Stage 1: AI/NLP candidate extraction (raises AIEngineError subclasses handled in main.py).
    candidates = candidate_analyzer(original_request_text)

    # Stage 2: EvidenceGuard deterministic quote and span verification.
    guard_result = guard_evidence_bundle(
        original_request_text,
        candidates.requirements,
        unsupported_candidates=candidates.unsupported_candidates,
        components=candidates.components,
    )

    # Stage 3: Contradiction validation and deterministic cross-requirement conflict checks.
    conflict_result = process_contradictions(
        original_request_text,
        guard_result.requirements,
        candidate_contradictions=candidates.potential_contradictions,
        unresolved_candidates=candidates.unresolved_contradictions,
    )

    # Stage 4: ScopeLens explainable requirement-completeness assessment.
    scope_result = assess_scope_detailed(
        candidates.applicable_dimensions,
        conflict_result.requirements,
        conflict_result.contradictions,
        unresolved_contradictions=conflict_result.unresolved_contradictions,
        unsupported_candidates=guard_result.unsupported_candidates,
    )

    # Stages 5 & 6: Downstream dependencies owned by Sulakshana.
    # Never fabricate mock output if these modules are not yet implemented.
    try:
        questions = question_generator(
            conflict_result.requirements,
            conflict_result.contradictions,
            scope_result.critical_blockers,
        )
        structured_brief, confirmed_deliverables, pending_decisions = brief_builder_fn(
            conflict_result.requirements,
            questions,
        )
    except NotImplementedError as exc:
        logger.info("Analysis halted at unimplemented downstream dependency: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=(
                "POST /api/analyze downstream pipeline stage is not yet implemented: "
                f"{exc}"
            ),
        ) from None

    analysis_id = f"analysis-{uuid4().hex[:12]}"
    request_sha256 = hashlib.sha256(original_request_text.encode("utf-8")).hexdigest()

    provenance = AnalysisProvenance(
        analysis_id=analysis_id,
        generated_at=datetime.now(timezone.utc),
        model_version=candidates.model_name,
        original_request_sha256=request_sha256,
        input_treated_as_untrusted=True,
        manual_edits_present=False,
        last_edited_at=None,
        edit_history=[],
    )

    metadata = _build_metadata(
        stage_status="verified_pipeline",
        unsupported_count=len(guard_result.unsupported_candidates),
        unresolved_conflict_count=len(conflict_result.unresolved_contradictions),
        reclassified_count=len(conflict_result.reclassified_requirement_ids),
        guard_downgraded_count=guard_result.downgraded_count,
        guard_flagged_count=guard_result.flagged_count,
        component_mapping_count=len(candidates.requirement_components),
        unresolved_decision_count=len(scope_result.unresolved_decisions),
        client_label=payload.client_label,
    )

    # Keep only component mappings for requirements still present after verification.
    valid_req_ids = {r.id for r in conflict_result.requirements}
    filtered_req_components = {
        req_id: comps
        for req_id, comps in candidates.requirement_components.items()
        if req_id in valid_req_ids
    }

    response = AnalyzeResponse(
        original_request_text=original_request_text,
        project_types=candidates.project_types,
        is_hybrid=candidates.is_hybrid,
        components=guard_result.components,
        applicable_dimensions=candidates.applicable_dimensions,
        requirements=conflict_result.requirements,
        contradictions=conflict_result.contradictions,
        readiness=scope_result.readiness,
        critical_blockers=scope_result.critical_blockers,
        risks=scope_result.risks,
        prioritised_questions=questions,
        structured_brief=structured_brief,
        confirmed_deliverables=confirmed_deliverables,
        pending_decisions=pending_decisions,
        unsupported_candidates=guard_result.unsupported_candidates,
        unresolved_contradictions=conflict_result.unresolved_contradictions,
        requirement_components=filtered_req_components,
        provenance=provenance,
        metadata=metadata,
    )

    logger.info(
        "Completed analysis %s (requirements=%d, contradictions=%d, unresolved_conflicts=%d, unsupported=%d)",
        analysis_id,
        len(response.requirements),
        len(response.contradictions),
        len(response.unresolved_contradictions),
        len(response.unsupported_candidates),
    )
    return response
