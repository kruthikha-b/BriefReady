"""ScopeLens — deterministic project readiness assessment service (Owner: Charitha).

Computes requirement completeness across applicable project-specific dimensions:
    readiness.score = (resolved applicable weight / total applicable weight) * 100

Core invariants:
- Repeated identical requirements and shared hybrid dimensions are never double-counted.
- Optional/irrelevant dimensions are excluded from the denominator (never penalised).
- written_scope_confirmation is a review activity, NOT automatically a missing
  technical requirement, so its default scoring weight is 0.0 (applicable=False).
- Unresolved contradictions, unsupported extraction failures, and ambiguous/Unclear
  decisions NEVER contribute as resolved requirements.
- Critical blockers are surfaced independently of the overall score.
- readiness.score measures requirement completeness only — never project feasibility
  or probability of success.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from app.schemas import (
    ApplicableDimension,
    ContradictionItem,
    CriticalBlocker,
    PendingDecisionItem,
    ReadinessAssessment,
    ReadinessBreakdownItem,
    ReadinessLevel,
    RequirementItem,
    RiskItem,
    UnresolvedContradictionReview,
    UnsupportedCandidateReview,
)

# Configurable default dimension weights (core brief dimensions).
# Project-specific required dimensions default to DEFAULT_SPECIFIC_DIMENSION_WEIGHT.
DEFAULT_DIMENSION_WEIGHTS: Dict[str, float] = {
    "objectives": 1.5,
    "scope": 1.5,
    "features": 2.0,
    "constraints": 1.0,
    "budget": 1.5,
    "timeline": 1.5,
    "responsibilities": 1.0,
    "dependencies": 1.0,
    "acceptance_criteria": 1.0,
    "exclusions": 0.75,
    "revision_limits": 0.5,
    "written_scope_confirmation": 0.0,  # Review activity, not a missing technical requirement.
}

DEFAULT_SPECIFIC_DIMENSION_WEIGHT: float = 1.0
REVIEW_ONLY_DIMENSIONS: Set[str] = {"written_scope_confirmation"}
HIGH_STAKES_BLOCKER_DIMENSIONS: Set[str] = {
    "objectives",
    "scope",
    "features",
    "budget",
    "timeline",
    "acceptance_criteria",
}


@dataclass
class ScopeAssessmentResult:
    """Extended ScopeLens assessment including unresolved decisions list."""

    readiness: ReadinessAssessment
    critical_blockers: List[CriticalBlocker] = field(default_factory=list)
    risks: List[RiskItem] = field(default_factory=list)
    unresolved_decisions: List[PendingDecisionItem] = field(default_factory=list)


def _deduplicate_dimensions(
    applicable_dimensions: Sequence[ApplicableDimension],
) -> List[ApplicableDimension]:
    """Deduplicate shared hybrid-project dimensions by key while preserving order."""
    by_key: Dict[str, ApplicableDimension] = {}
    ordered_keys: List[str] = []
    for dim in applicable_dimensions:
        if dim.key not in by_key:
            by_key[dim.key] = dim
            ordered_keys.append(dim.key)
        else:
            existing = by_key[dim.key]
            # If any component marks a shared dimension required, keep required=True.
            if dim.required and not existing.required:
                by_key[dim.key] = existing.model_copy(update={"required": True})
    return [by_key[k] for k in ordered_keys]


def _requirement_dedup_key(req: RequirementItem) -> Tuple[str, str, str, Tuple[Tuple[int, int], ...]]:
    """Canonical signature for collapsing duplicate repeated requirements."""
    norm_desc = " ".join(req.description.lower().split())
    spans = tuple(sorted((ev.start_char, ev.end_char) for ev in req.evidence))
    return (req.category, req.status, norm_desc, spans)


def _deduplicate_requirements(
    requirements: Sequence[RequirementItem],
) -> Tuple[List[RequirementItem], int]:
    """Deduplicate repeated identical requirements; returns (unique_items, removed_count)."""
    unique: List[RequirementItem] = []
    seen: Set[Tuple[str, str, str, Tuple[Tuple[int, int], ...]]] = set()
    removed = 0
    for req in requirements:
        key = _requirement_dedup_key(req)
        if key in seen:
            removed += 1
            continue
        seen.add(key)
        unique.append(req)
    return unique, removed


def _determine_level(score: float) -> ReadinessLevel:
    if score < 40.0:
        return "Not Ready"
    if score < 70.0:
        return "Needs Clarification"
    if score < 90.0:
        return "Mostly Ready"
    return "Ready"


def _is_requirement_resolved(
    req: RequirementItem,
    conflicted_req_ids: Set[str],
) -> bool:
    """Return True strictly when a requirement is unambiguously confirmed and verified."""
    if req.status != "Confirmed":
        return False
    if req.id in conflicted_req_ids:
        return False
    is_manual_verified = req.edit_provenance.source == "manual_edit" and bool(
        req.verification.quote_matched_exactly or req.verification.semantic_verified
    )
    if not req.verification.quote_matched_exactly and not is_manual_verified:
        return False
    return True


def _resolve_dimension_weight(
    dim: ApplicableDimension,
    overrides: Dict[str, float],
) -> Tuple[float, bool]:
    """Return (weight, applicable_for_scoring)."""
    if not dim.required:
        return 0.0, False
    if dim.key in overrides:
        w = max(0.0, float(overrides[dim.key]))
        return w, w > 0.0
    if dim.key in REVIEW_ONLY_DIMENSIONS:
        return 0.0, False
    w = DEFAULT_DIMENSION_WEIGHTS.get(dim.key, DEFAULT_SPECIFIC_DIMENSION_WEIGHT)
    return max(0.0, float(w)), w > 0.0


def _build_critical_blockers(
    dimensions: Sequence[ApplicableDimension],
    weight_map: Dict[str, Tuple[float, bool]],
    unique_reqs: Sequence[RequirementItem],
    contradictions: Sequence[ContradictionItem],
    unresolved_contradictions: Sequence[UnresolvedContradictionReview],
    unsupported_candidates: Sequence[UnsupportedCandidateReview],
    conflicted_req_ids: Set[str],
) -> List[CriticalBlocker]:
    blockers: List[CriticalBlocker] = []

    def _add(requirement_id: Optional[str], category: str, description: str, impact: str) -> None:
        blockers.append(
            CriticalBlocker(
                id=f"BLK-{len(blockers) + 1:03d}",
                requirement_id=requirement_id,
                category=category,
                description=description,
                impact=impact,
            )
        )

    # 1. Open Critical/High contradictions.
    for con in contradictions:
        if con.resolution_status == "Resolved":
            continue
        if con.severity in ("Critical", "High"):
            first_req = con.requirement_ids[0] if con.requirement_ids else None
            _add(
                first_req,
                "contradiction",
                f"Unresolved {con.severity.lower()} contradiction ({con.id}): {con.description}",
                "Conflicting client statements block reliable scoping and brief confirmation.",
            )

    # 2. Critical unresolved contradiction candidates.
    for uncon in unresolved_contradictions:
        if uncon.severity == "Critical":
            first_req = uncon.linked_requirement_ids[0] if uncon.linked_requirement_ids else None
            cat = uncon.requirement_categories[0] if uncon.requirement_categories else "contradiction"
            _add(
                first_req,
                cat,
                f"Unresolved critical conflict candidate ({uncon.id}): {uncon.description}",
                "Potential conflict cannot enter confirmed scope until reviewed by the client.",
            )

    # 3. Unsupported extraction failures that were originally emitted as Confirmed.
    for diag in unsupported_candidates:
        if diag.diagnostic_type == "unsupported_quote_candidate" and diag.original_status == "Confirmed":
            _add(
                None,
                diag.category,
                f"Unsupported AI extraction candidate ({diag.id}) lacked verifiable source evidence: {diag.description}",
                "Cannot be promoted to confirmed scope or treated as a reliable requirement.",
            )

    # 4. Missing or Unclear high-stakes core dimensions (skip review-only & optional dims).
    reqs_by_cat: Dict[str, List[RequirementItem]] = {}
    for req in unique_reqs:
        reqs_by_cat.setdefault(req.category, []).append(req)

    for dim in dimensions:
        if dim.key not in HIGH_STAKES_BLOCKER_DIMENSIONS or dim.key in REVIEW_ONLY_DIMENSIONS:
            continue
        _, applicable = weight_map[dim.key]
        if not applicable:
            continue
        cat_reqs = reqs_by_cat.get(dim.key, [])
        if not cat_reqs:
            _add(
                None,
                dim.key,
                f"Applicable high-stakes dimension '{dim.label}' has no stated requirement.",
                f"Project scoping cannot be finalized without defining {dim.label}.",
            )
            continue

        # Avoid duplicating a blocker already created solely by a contradiction.
        unresolved_non_conflict = [
            r for r in cat_reqs
            if not _is_requirement_resolved(r, conflicted_req_ids) and r.id not in conflicted_req_ids
        ]
        if unresolved_non_conflict:
            sample = unresolved_non_conflict[0]
            _add(
                sample.id,
                dim.key,
                f"'{dim.label}' is {sample.status.lower()} and requires confirmation before finalizing scope.",
                f"Ambiguous or missing {dim.label.lower()} creates rework and scope-creep risk.",
            )

    return blockers


def _build_risks(
    dimensions: Sequence[ApplicableDimension],
    weight_map: Dict[str, Tuple[float, bool]],
    unique_reqs: Sequence[RequirementItem],
    contradictions: Sequence[ContradictionItem],
    unresolved_contradictions: Sequence[UnresolvedContradictionReview],
    unsupported_candidates: Sequence[UnsupportedCandidateReview],
    conflicted_req_ids: Set[str],
) -> List[RiskItem]:
    risks: List[RiskItem] = []

    def _add(
        severity: str,
        category: str,
        description: str,
        req_ids: List[str],
        mitigation: str,
    ) -> None:
        risks.append(
            RiskItem(
                id=f"RSK-{len(risks) + 1:03d}",
                severity=severity,  # type: ignore[arg-type]
                category=category,
                description=description,
                requirement_ids=req_ids,
                mitigation=mitigation,
            )
        )

    reqs_by_cat: Dict[str, List[RequirementItem]] = {}
    for req in unique_reqs:
        reqs_by_cat.setdefault(req.category, []).append(req)

    def _unresolved_ids(cat: str) -> List[str]:
        return [
            r.id for r in reqs_by_cat.get(cat, [])
            if not _is_requirement_resolved(r, conflicted_req_ids)
        ]

    # Scope risk
    scope_unres = _unresolved_ids("scope") + _unresolved_ids("exclusions")
    if scope_unres:
        _add(
            "High",
            "scope",
            "Open-ended or undefined scope boundaries and exclusions increase the risk of unbudgeted scope creep.",
            list(dict.fromkeys(scope_unres)),
            "Confirm explicit in-scope deliverables and list out-of-scope exclusions before kickoff.",
        )

    # Deadline / timeline risk
    time_unres = _unresolved_ids("timeline")
    if time_unres:
        sev = "Critical" if any(r_id in conflicted_req_ids for r_id in time_unres) else "High"
        _add(
            sev,
            "timeline",
            "Delivery timeline is missing, vague, or contains conflicting target dates/durations.",
            time_unres,
            "Confirm one firm launch deadline and phased milestone schedule in writing.",
        )

    # Cost / budget risk
    budget_unres = _unresolved_ids("budget")
    if budget_unres:
        sev = "Critical" if any(r_id in conflicted_req_ids for r_id in budget_unres) else "High"
        _add(
            sev,
            "budget",
            "Project budget ceiling, currency, or commercial boundary is unresolved or conflicting.",
            budget_unres,
            "Agree on a fixed budget cap, currency, and third-party fee exclusions before development.",
        )

    # Dependency & responsibility risk
    dep_unres = _unresolved_ids("dependencies") + _unresolved_ids("responsibilities")
    if dep_unres:
        _add(
            "Medium",
            "dependencies",
            "Client-side dependencies or team ownership boundaries are unclear or unconfirmed.",
            list(dict.fromkeys(dep_unres)),
            "Assign named owners and firm delivery dates for all assets, credentials, and external access.",
        )

    # Revision limits risk
    rev_unres = _unresolved_ids("revision_limits")
    if rev_unres and weight_map.get("revision_limits", (0.0, False))[1]:
        _add(
            "Low",
            "revision_limits",
            "No limit is specified for design or implementation revision rounds.",
            rev_unres,
            "Define included revision rounds and change-request approval rules.",
        )

    # Contradiction risks
    for con in contradictions:
        if con.resolution_status != "Resolved":
            _add(
                con.severity,
                "contradiction",
                f"Active conflict ({con.id}): {con.description}",
                list(con.requirement_ids),
                "Present both verbatim quotes to the client and obtain a single confirmed decision.",
            )

    for uncon in unresolved_contradictions:
        _add(
            uncon.severity,
            "contradiction",
            f"Unresolved conflict candidate ({uncon.id}): {uncon.description}",
            list(uncon.linked_requirement_ids),
            "Review conflict candidate with the client to confirm whether statements actually conflict.",
        )

    # Unsupported extraction risks
    for diag in unsupported_candidates:
        _add(
            "Medium" if diag.diagnostic_type == "partial_unmatched_quote" else "High",
            diag.category,
            f"Extraction evidence issue ({diag.id}): {diag.reason}",
            [],
            "Review original request text manually; do not treat ungrounded candidate claims as confirmed.",
        )

    return risks


def _build_unresolved_decisions(
    unique_reqs: Sequence[RequirementItem],
    conflicted_req_ids: Set[str],
) -> List[PendingDecisionItem]:
    """Produce PendingDecisionItem list for unresolved requirements without inventing question IDs."""
    items: List[PendingDecisionItem] = []
    for req in unique_reqs:
        if req.status == "Confirmed" and req.id not in conflicted_req_ids:
            continue
        pending_status = "Missing" if req.status == "Missing" else "Unclear"
        label = req.category.replace("_", " ").title()
        reason = req.clarification_needed or req.verification.flagged_reason or f"{label} requires client confirmation."
        items.append(
            PendingDecisionItem(
                id=f"PND-{len(items) + 1:03d}",
                title=f"{label} Decision",
                category=req.category,
                reason=reason,
                requirement_ids=[req.id],
                status=pending_status,  # type: ignore[arg-type]
                question_id=None,
            )
        )
    return items


def assess_scope_detailed(
    applicable_dimensions: List[ApplicableDimension],
    requirements: List[RequirementItem],
    contradictions: List[ContradictionItem],
    *,
    unresolved_contradictions: Optional[Sequence[UnresolvedContradictionReview]] = None,
    unsupported_candidates: Optional[Sequence[UnsupportedCandidateReview]] = None,
    dimension_weights: Optional[Dict[str, float]] = None,
) -> ScopeAssessmentResult:
    """Compute explainable readiness score, breakdown, blockers, risks, and unresolved decisions."""
    overrides = dimension_weights or {}
    unres_cons = list(unresolved_contradictions or [])
    unsup_diags = list(unsupported_candidates or [])

    unique_dims = _deduplicate_dimensions(applicable_dimensions)
    unique_reqs, duplicate_req_count = _deduplicate_requirements(requirements)

    # Collect IDs of requirements involved in open/unresolved contradictions.
    conflicted_req_ids: Set[str] = set()
    for con in contradictions:
        if con.resolution_status != "Resolved":
            conflicted_req_ids.update(con.requirement_ids)
    for uncon in unres_cons:
        conflicted_req_ids.update(uncon.linked_requirement_ids)

    # Track categories with full unsupported quote failures (cannot be marked fully resolved).
    unsupported_cats: Set[str] = {
        d.category for d in unsup_diags if d.diagnostic_type == "unsupported_quote_candidate"
    }

    reqs_by_cat: Dict[str, List[RequirementItem]] = {}
    for req in unique_reqs:
        reqs_by_cat.setdefault(req.category, []).append(req)

    weight_map: Dict[str, Tuple[float, bool]] = {
        dim.key: _resolve_dimension_weight(dim, overrides) for dim in unique_dims
    }

    breakdown: List[ReadinessBreakdownItem] = []
    total_applicable_weight = 0.0
    resolved_applicable_weight = 0.0
    resolved_dim_count = 0
    applicable_dim_count = 0
    excluded_optional: List[str] = []
    excluded_review: List[str] = []

    for dim in unique_dims:
        weight, applicable = weight_map[dim.key]
        cat_reqs = reqs_by_cat.get(dim.key, [])

        confirmed_count = 0
        unclear_count = 0
        missing_count = 0
        resolved_count = 0

        for req in cat_reqs:
            if req.status == "Confirmed":
                confirmed_count += 1
            elif req.status == "Unclear":
                unclear_count += 1
            else:
                missing_count += 1

            if _is_requirement_resolved(req, conflicted_req_ids):
                resolved_count += 1

        if not cat_reqs:
            resolved_ratio = 0.0
            dim_score = 0.0
        else:
            resolved_ratio = resolved_count / len(cat_reqs)
            dim_score = round(resolved_ratio * 100.0, 1)

        # If a dimension experienced an unsupported extraction failure and has no resolved item, keep 0.
        if dim.key in unsupported_cats and resolved_count == 0:
            resolved_ratio = 0.0
            dim_score = 0.0

        if applicable:
            applicable_dim_count += 1
            total_applicable_weight += weight
            # Accumulate exact unrounded ratio to avoid rounding drift on multi-item dimensions.
            resolved_applicable_weight += weight * resolved_ratio
            if dim_score == 100.0 and dim.key not in unsupported_cats:
                resolved_dim_count += 1
        elif dim.key in REVIEW_ONLY_DIMENSIONS:
            excluded_review.append(dim.label)
        else:
            excluded_optional.append(dim.label)

        breakdown.append(
            ReadinessBreakdownItem(
                dimension=dim.key,
                label=dim.label,
                weight=round(weight, 3),
                applicable=applicable,
                confirmed_count=confirmed_count,
                unclear_count=unclear_count,
                missing_count=missing_count,
                score=dim_score,
            )
        )

    overall_score = (
        round((resolved_applicable_weight / total_applicable_weight) * 100.0, 1)
        if total_applicable_weight > 0.0
        else 0.0
    )
    level = _determine_level(overall_score)

    critical_blockers = _build_critical_blockers(
        unique_dims,
        weight_map,
        unique_reqs,
        contradictions,
        unres_cons,
        unsup_diags,
        conflicted_req_ids,
    )
    risks = _build_risks(
        unique_dims,
        weight_map,
        unique_reqs,
        contradictions,
        unres_cons,
        unsup_diags,
        conflicted_req_ids,
    )
    unresolved_decisions = _build_unresolved_decisions(unique_reqs, conflicted_req_ids)

    open_contradictions = sum(1 for c in contradictions if c.resolution_status != "Resolved")
    reasoning_parts: List[str] = [
        (
            f"Readiness score is {overall_score:.1f}% ({resolved_applicable_weight:.2f} / "
            f"{total_applicable_weight:.2f} resolved applicable weight across {applicable_dim_count} "
            f"scored dimensions; {resolved_dim_count} fully resolved)."
        )
    ]
    if open_contradictions or unres_cons:
        reasoning_parts.append(
            f"{open_contradictions} active contradiction(s) and {len(unres_cons)} unresolved conflict candidate(s) "
            "prevent affected items from counting as resolved."
        )
    if unsup_diags:
        reasoning_parts.append(
            f"{len(unsup_diags)} unsupported extraction diagnostic(s) are excluded from resolved weight and flagged for review."
        )
    if duplicate_req_count:
        reasoning_parts.append(
            f"{duplicate_req_count} duplicate requirement entry/entries were collapsed to prevent double-counting."
        )
    if excluded_review:
        reasoning_parts.append(
            f"Review-only activity excluded from technical completeness penalty: {', '.join(excluded_review)}."
        )
    if excluded_optional:
        reasoning_parts.append(
            f"Optional/non-applicable dimension(s) excluded from denominator: {', '.join(excluded_optional)}."
        )
    if critical_blockers:
        reasoning_parts.append(
            f"{len(critical_blockers)} critical blocker(s) are reported independently of the score and must be addressed before kickoff."
        )
    reasoning_parts.append(
        "This score measures requirement completeness across applicable dimensions only, "
        "not project feasibility or probability of success."
    )

    readiness = ReadinessAssessment(
        score=overall_score,
        level=level,
        basis="Resolved applicable weight / total applicable weight * 100 (duplicates excluded; contradictions and unsupported items count as 0)",
        reasoning=" ".join(reasoning_parts),
        breakdown=breakdown,
    )

    return ScopeAssessmentResult(
        readiness=readiness,
        critical_blockers=critical_blockers,
        risks=risks,
        unresolved_decisions=unresolved_decisions,
    )


def assess_scope(
    applicable_dimensions: List[ApplicableDimension],
    requirements: List[RequirementItem],
    contradictions: List[ContradictionItem],
    *,
    unresolved_contradictions: Optional[Sequence[UnresolvedContradictionReview]] = None,
    unsupported_candidates: Optional[Sequence[UnsupportedCandidateReview]] = None,
    dimension_weights: Optional[Dict[str, float]] = None,
) -> Tuple[ReadinessAssessment, List[CriticalBlocker], List[RiskItem]]:
    """Compute requirement completeness readiness, blockers, and risks.

    Preserves the shared foundation signature while accepting optional unresolved
    contradictions, unsupported candidate diagnostics, and weight overrides.
    """
    result = assess_scope_detailed(
        applicable_dimensions,
        requirements,
        contradictions,
        unresolved_contradictions=unresolved_contradictions,
        unsupported_candidates=unsupported_candidates,
        dimension_weights=dimension_weights,
    )
    return result.readiness, result.critical_blockers, result.risks
