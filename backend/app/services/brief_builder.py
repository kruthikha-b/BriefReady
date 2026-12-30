"""BriefBuilder — confirmed-only structured brief, deliverables checklist, and pending decisions.

Owner: Sulakshana.

Integrity invariants:
- Only requirements with status='Confirmed' and verified evidence (or explicit
  manual edits preserving edit_provenance='manual_edit') may appear as agreed
  project details or confirmed_deliverables.
- Missing decisions, Unclear items, conflicting deadlines, and unsupported
  claims MUST NEVER become confirmed_deliverables or agreed brief fields.
- Unresolved brief sections MUST have status='To be confirmed' and exact
  value='To be confirmed'.
- Preserves the shared 2-argument interface:
      build_brief_and_checklists(requirements, questions)
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.schemas import (
    UNRESOLVED_TEXT,
    BriefFieldStatus,
    BriefSection,
    ClarificationQuestion,
    ContradictionItem,
    CriticalBlocker,
    DeliverableItem,
    EditProvenance,
    PendingDecisionItem,
    RequirementItem,
    StructuredBrief,
)

# Canonical 12 StructuredBrief sections in contract order.
BRIEF_SECTION_ORDER: Tuple[str, ...] = (
    "objectives",
    "scope",
    "features",
    "constraints",
    "budget",
    "timeline",
    "responsibilities",
    "dependencies",
    "acceptance_criteria",
    "exclusions",
    "revision_limits",
    "written_scope_confirmation",
)

_SECTION_LABELS: Dict[str, str] = {
    "objectives": "Objectives",
    "scope": "Scope",
    "features": "Features",
    "constraints": "Constraints",
    "budget": "Budget",
    "timeline": "Timeline",
    "responsibilities": "Responsibilities",
    "dependencies": "Dependencies",
    "acceptance_criteria": "Acceptance Criteria",
    "exclusions": "Exclusions",
    "revision_limits": "Revision Limits",
    "written_scope_confirmation": "Written Scope Confirmation",
}

# Maps common + project-specific dimension keys into the 12 StructuredBrief sections.
_CATEGORY_TO_SECTION: Dict[str, str] = {
    # Core 12
    "objectives": "objectives",
    "scope": "scope",
    "features": "features",
    "constraints": "constraints",
    "budget": "budget",
    "timeline": "timeline",
    "responsibilities": "responsibilities",
    "dependencies": "dependencies",
    "acceptance_criteria": "acceptance_criteria",
    "exclusions": "exclusions",
    "revision_limits": "revision_limits",
    "written_scope_confirmation": "written_scope_confirmation",
    # Project-specific mappings (from app.ai.dimensions)
    "target_users_context": "objectives",
    "deliverable_format": "scope",
    "seo_accessibility": "scope",
    "payment_tax_checkout": "features",
    "catalog_inventory": "features",
    "shipping_fulfillment": "features",
    "offline_push_capabilities": "features",
    "device_permissions": "features",
    "metrics_kpis": "features",
    "export_reporting": "features",
    "design_deliverables_handoff": "features",
    "user_research_testing": "features",
    "prototype_interactivity": "features",
    "legal_compliance": "constraints",
    "responsive_browsers": "constraints",
    "target_platforms_os": "constraints",
    "auth_security": "constraints",
    "brand_guidelines": "constraints",
    "hosting_deployment": "responsibilities",
    "app_store_submission": "responsibilities",
    "deployment_environments": "responsibilities",
    "role_based_access": "responsibilities",
    "content_assets": "dependencies",
    "architecture_integrations": "dependencies",
    "data_model_migration": "dependencies",
    "data_sources_pipelines": "dependencies",
    "approval_workflow": "written_scope_confirmation",
}

# Categories whose confirmed requirements represent concrete deliverables in the checklist.
_DELIVERABLE_CATEGORIES: Set[str] = {
    "objectives",
    "features",
    "scope",
    "payment_tax_checkout",
    "catalog_inventory",
    "shipping_fulfillment",
    "offline_push_capabilities",
    "device_permissions",
    "metrics_kpis",
    "export_reporting",
    "design_deliverables_handoff",
    "user_research_testing",
    "prototype_interactivity",
    "deliverable_format",
    "seo_accessibility",
}

_CONFLICT_KEYWORDS: Tuple[str, ...] = (
    "conflict",
    "contradict",
    "mutually",
    "versus",
    "inconsistent",
)

_DURATION_PATTERN = re.compile(
    r"\b(\d+)\s*(day|days|week|weeks|month|months|quarter|quarters|year|years)\b",
    re.IGNORECASE,
)


def _normalize_category(category: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", (category or "scope").strip().lower()).strip("_") or "scope"


def _map_to_section(category: str) -> str:
    return _CATEGORY_TO_SECTION.get(_normalize_category(category), "scope")


def _clean_sentence(text: str) -> str:
    cleaned = " ".join((text or "").strip().split())
    if not cleaned:
        return ""
    if cleaned[-1] not in ".!?":
        cleaned = f"{cleaned}."
    return cleaned


def _extract_duration_signatures(text: str) -> Set[str]:
    """Extract normalized duration tokens like '3 week', '8 week' to spot deadline conflicts."""
    sigs: Set[str] = set()
    for amount, unit in _DURATION_PATTERN.findall(text or ""):
        norm_unit = unit.lower().rstrip("s")
        sigs.add(f"{int(amount)} {norm_unit}")
    return sigs


def _is_requirement_flagged_conflicting(req: RequirementItem) -> bool:
    combined = " ".join(
        [
            req.verification.flagged_reason or "",
            req.description or "",
        ]
    ).lower()
    return any(kw in combined for kw in _CONFLICT_KEYWORDS)


def _find_conflicted_requirement_ids(
    requirements: Sequence[RequirementItem],
    contradictions: Optional[Sequence[ContradictionItem]],
    questions: Sequence[ClarificationQuestion],
) -> Tuple[Set[str], Set[str]]:
    """Identify requirement IDs and brief sections affected by open conflicts.

    Works both when explicit contradictions are supplied AND under the
    2-argument contract (using timeline conflict heuristics and question hints).
    """
    conflicted_req_ids: Set[str] = set()
    conflicted_sections: Set[str] = set()
    req_map = {r.id: r for r in requirements}

    # 1. Explicit contradictions passed by the pipeline.
    for conflict in contradictions or []:
        if conflict.resolution_status == "Resolved":
            continue
        desc_low = conflict.description.lower()
        is_timeline_conflict = any(
            k in desc_low for k in ("week", "day", "month", "deadline", "launch", "schedule", "timeline")
        )
        is_budget_conflict = any(k in desc_low for k in ("budget", "cost", "price", "currency", "$"))

        linked_reqs = [req_map[rid] for rid in conflict.requirement_ids if rid in req_map]
        # Collect categories present in the conflict.
        linked_sections = {_map_to_section(r.category) for r in linked_reqs}

        if is_timeline_conflict:
            conflicted_sections.add("timeline")
        if is_budget_conflict:
            conflicted_sections.add("budget")

        # Mark any requirement directly in the conflicted topic, or all non-confirmed
        # requirements linked to the contradiction. If multiple Confirmed requirements
        # directly contradict each other (e.g., two Confirmed timeline items), withhold both!
        confirmed_linked = [r for r in linked_reqs if r.status == "Confirmed"]
        if len(confirmed_linked) >= 2:
            # Two confirmed items conflict with each other: withhold both unless the conflict
            # is specifically about timeline/budget and only one item belongs to that topic.
            same_topic_confirmed = [
                r
                for r in confirmed_linked
                if (is_timeline_conflict and _map_to_section(r.category) == "timeline")
                or (is_budget_conflict and _map_to_section(r.category) == "budget")
            ]
            targets = same_topic_confirmed if same_topic_confirmed else confirmed_linked
            for r in targets:
                conflicted_req_ids.add(r.id)
                conflicted_sections.add(_map_to_section(r.category))
        else:
            for r in linked_reqs:
                sec = _map_to_section(r.category)
                if r.status != "Confirmed" or (
                    (is_timeline_conflict and sec == "timeline")
                    or (is_budget_conflict and sec == "budget")
                    or len(linked_sections) == 1
                ):
                    conflicted_req_ids.add(r.id)

    # 2. Internal conflict markers on individual requirements.
    for req in requirements:
        if _is_requirement_flagged_conflicting(req):
            conflicted_req_ids.add(req.id)
            conflicted_sections.add(_map_to_section(req.category))

    # 3. Heuristic check across timeline requirements (covers 2-arg calls without contradictions).
    timeline_reqs = [r for r in requirements if _map_to_section(r.category) == "timeline"]
    all_durations: Set[str] = set()
    for r in timeline_reqs:
        evidence_text = " ".join(ev.quote for ev in r.evidence)
        durs = _extract_duration_signatures(r.description + " " + evidence_text)
        if len(durs) >= 2:
            conflicted_req_ids.add(r.id)
            conflicted_sections.add("timeline")
        all_durations.update(durs)
    if len(all_durations) >= 2 and len(timeline_reqs) >= 2:
        conflicted_sections.add("timeline")
        for r in timeline_reqs:
            conflicted_req_ids.add(r.id)

    # 4. Question hints mentioning conflicts/contradictions.
    for q in questions:
        if q.status == "Answered":
            continue
        combined = f"{q.question} {q.reason}".lower()
        if any(kw in combined for kw in _CONFLICT_KEYWORDS):
            sec = _map_to_section(q.category)
            if sec in ("timeline", "budget"):
                conflicted_sections.add(sec)
                for rid in q.requirement_ids:
                    r = req_map.get(rid)
                    if r and _map_to_section(r.category) == sec:
                        conflicted_req_ids.add(rid)

    return conflicted_req_ids, conflicted_sections


def _is_verified_confirmed(req: RequirementItem, conflicted_req_ids: Set[str]) -> bool:
    """Return True strictly when a requirement may enter confirmed brief/deliverables."""
    if req.status != "Confirmed":
        return False
    if not req.evidence:
        return False
    if req.id in conflicted_req_ids:
        return False
    if req.edit_provenance.source == "manual_edit":
        return True
    # For AI-extracted requirements, exact quote match is required.
    # Note: quote_matched_exactly verifies string presence only, not semantic proof.
    return bool(req.verification.quote_matched_exactly)


def _derive_provenance(items: Sequence[RequirementItem]) -> EditProvenance:
    """Preserve manual_edit provenance if any contributing requirement was manually edited."""
    manual_items = [r for r in items if r.edit_provenance.source == "manual_edit"]
    if not manual_items:
        return EditProvenance(source="ai_extracted")

    latest = max(
        manual_items,
        key=lambda r: r.edit_provenance.edited_at.isoformat() if r.edit_provenance.edited_at else "",
    )
    return EditProvenance(
        source="manual_edit",
        edited_at=latest.edit_provenance.edited_at,
        edited_by=latest.edit_provenance.edited_by,
        previous_value=latest.edit_provenance.previous_value,
        note="Includes manually edited requirement(s); not solely AI/source-extracted.",
    )


def _make_deliverable_title(text: str, category: str = "features") -> str:
    """Generate a clear, untruncated title from a single confirmed requirement clause."""
    desc = " ".join((text or "").strip().split()).rstrip(".,;:")
    if not desc:
        return f"Confirmed {_SECTION_LABELS.get(_map_to_section(category), 'Deliverable')}"

    # Trim leading action verbs only to keep titles crisp without losing meaning or truncating.
    trimmed = re.sub(
        r"^(build|launch|create|develop|implement|provide|include|add|deliver|allow\s+customers\s+to|enable|so\s+customers\s+can)\s+(an?\s+|the\s+)?",
        "",
        desc,
        flags=re.IGNORECASE,
    ).strip()

    candidate = trimmed or desc
    return candidate[0].upper() + candidate[1:]


_NON_DELIVERABLE_CLAUSE_PATTERN = re.compile(
    r"\b(budget|cost|deadline|weeks?|months?|roughly|flexible|modern|clean|fast|scalable|to\s+be\s+confirmed)\b",
    re.IGNORECASE,
)

_ACTIONABLE_LIST_INTRO_PATTERN = re.compile(
    r"^(?P<head>.+?)\s+(?:so\s+customers\s+can|where\s+(?:our\s+)?team\s+can|enabling|allowing\s+users\s+to|for|with)\s+(?P<items>.+)$",
    re.IGNORECASE,
)


def _split_actionable_deliverables(req: RequirementItem) -> List[Tuple[str, str]]:
    """Split multi-feature confirmed requirements into individual, non-truncated checklist items.

    Never invents features: only splits explicit comma/'and'-separated lists inside a
    verified Confirmed requirement description.
    """
    desc = _clean_sentence(req.description).rstrip(".")
    if not desc:
        return []

    raw_items: List[str] = []
    intro_match = _ACTIONABLE_LIST_INTRO_PATTERN.match(desc)
    if intro_match:
        tail = intro_match.group("items").strip()
        if "," in tail or " and " in tail.lower():
            parts = [
                p.strip(" .,;:")
                for p in re.split(r",\s*(?:and\s+)?|\s+and\s+", tail)
                if p.strip(" .,;:")
            ]
            # Only split when each part looks like a concrete standalone action/feature.
            if len(parts) >= 2 and all(len(p.split()) >= 2 and len(p.split()) <= 10 for p in parts):
                # Exclude vague/non-deliverable fragments.
                valid_parts = [p for p in parts if not _NON_DELIVERABLE_CLAUSE_PATTERN.search(p)]
                if len(valid_parts) >= 2:
                    raw_items = valid_parts

    if not raw_items:
        return [(_make_deliverable_title(desc, req.category), _clean_sentence(desc))]

    result: List[Tuple[str, str]] = []
    for part in raw_items:
        title = _make_deliverable_title(part, req.category)
        sentence = _clean_sentence(f"{title}")
        result.append((title, sentence))
    return result


def _build_section(
    section_key: str,
    confirmed: Sequence[RequirementItem],
    pending: Sequence[RequirementItem],
    *,
    is_conflicted: bool,
    all_confirmed_deliverables: Sequence[RequirementItem],
) -> BriefSection:
    """Build a single BriefSection while strictly obeying unresolved invariants."""
    all_ids = [r.id for r in confirmed] + [r.id for r in pending]
    unique_ids = list(dict.fromkeys(all_ids))

    # Special handling for objectives / features: only include confirmed details.
    if not confirmed:
        # Never show Unclear, Missing, or conflicting claims as agreed details.
        if is_conflicted or not pending:
            return BriefSection(
                value=UNRESOLVED_TEXT,
                status="To be confirmed",
                requirement_ids=unique_ids,
                edit_provenance=_derive_provenance(pending),
            )

        # For sections where partial phrasing helps flag pending decisions without
        # asserting unverified claims as agreed, only mark Partial when a specific
        # non-conflicting draft context is useful (otherwise keep "To be confirmed").
        if section_key in ("budget", "timeline", "acceptance_criteria", "revision_limits", "responsibilities", "exclusions", "written_scope_confirmation"):
            return BriefSection(
                value=UNRESOLVED_TEXT,
                status="To be confirmed",
                requirement_ids=unique_ids,
                edit_provenance=_derive_provenance(pending),
            )

        # For constraints/dependencies/scope with unclear source statements, explicitly
        # frame them as pending confirmation rather than agreed facts.
        unclear_only = [r for r in pending if r.status == "Unclear"]
        if unclear_only:
            pending_summary = " ".join(_clean_sentence(r.description) for r in unclear_only)
            return BriefSection(
                value=f"Pending confirmation (not yet agreed): {pending_summary}",
                status="Partial",
                requirement_ids=unique_ids,
                edit_provenance=_derive_provenance(unclear_only),
            )

        return BriefSection(
            value=UNRESOLVED_TEXT,
            status="To be confirmed",
            requirement_ids=unique_ids,
            edit_provenance=_derive_provenance(pending),
        )

    # We have verified confirmed requirements for this section.
    confirmed_text = " ".join(_clean_sentence(r.description) for r in confirmed)
    has_manual = any(r.edit_provenance.source == "manual_edit" for r in confirmed)
    manual_tag = " (includes manual edit)" if has_manual else ""

    if not pending and not is_conflicted:
        value = f"{confirmed_text} [Manually edited]" if has_manual else confirmed_text
        return BriefSection(
            value=value,
            status="Confirmed",
            requirement_ids=unique_ids,
            edit_provenance=_derive_provenance(confirmed),
        )

    # Partially defined section: clearly separate Confirmed details from Pending items.
    pending_parts: List[str] = []
    if is_conflicted:
        pending_parts.append("conflicting statement(s) require client confirmation")
    unverified_items = [
        r for r in pending if r.status == "Confirmed" and not r.verification.quote_matched_exactly
    ]
    unclear_items = [r for r in pending if r.status == "Unclear"]
    missing_items = [r for r in pending if r.status == "Missing"]
    if unverified_items:
        pending_parts.append(
            "awaiting evidence verification for "
            + "; ".join(r.description.rstrip(".") for r in unverified_items)
        )
    if unclear_items:
        pending_parts.append(
            "awaiting clarification on "
            + "; ".join(r.description.rstrip(".") for r in unclear_items)
        )
    if missing_items:
        cats = ", ".join(dict.fromkeys(_normalize_category(r.category).replace("_", " ") for r in missing_items))
        pending_parts.append(f"missing details for {cats}")

    value = (
        f"Confirmed{manual_tag}: {confirmed_text} "
        f"To be confirmed: {'; '.join(pending_parts)}."
    )
    return BriefSection(
        value=value,
        status="Partial",
        requirement_ids=unique_ids,
        edit_provenance=_derive_provenance(list(confirmed) + list(pending)),
    )


def _find_best_question_id(
    req: RequirementItem,
    questions: Sequence[ClarificationQuestion],
) -> Optional[str]:
    for q in questions:
        if req.id in q.requirement_ids:
            return q.id
    req_cat = _normalize_category(req.category)
    for q in questions:
        if _normalize_category(q.category) == req_cat:
            return q.id
    return None


def _build_pending_title(req: RequirementItem) -> str:
    cat = _normalize_category(req.category)
    label = _SECTION_LABELS.get(cat) or cat.replace("_", " ").title()
    if req.status == "Unclear":
        return f"Clarify {label} ({req.id})"
    return f"Confirm {label} ({req.id})"


def _build_written_scope_confirmation(
    *,
    sections: Dict[str, BriefSection],
    deliverables: Sequence[DeliverableItem],
    pending_decisions: Sequence[PendingDecisionItem],
    confirmation_confirmed_reqs: Sequence[RequirementItem],
    confirmation_pending_reqs: Sequence[RequirementItem],
    project_types: Optional[Sequence[str]],
    conflicted_sections: Set[str],
    has_manual_edits: bool,
) -> BriefSection:
    """Build a client-ready, copy-pasteable written scope confirmation section.

    Designed for sharing via email, messaging, or docs — no in-app approval
    or collaboration workflow is assumed.
    """
    all_ids = list(
        dict.fromkeys(
            [r.id for r in confirmation_confirmed_reqs]
            + [r.id for r in confirmation_pending_reqs]
            + [rid for d in deliverables for rid in d.requirement_ids]
        )
    )

    if not deliverables and not confirmation_confirmed_reqs:
        return BriefSection(
            value=UNRESOLVED_TEXT,
            status="To be confirmed",
            requirement_ids=[r.id for r in confirmation_pending_reqs],
            edit_provenance=_derive_provenance(confirmation_pending_reqs),
        )

    lines: List[str] = ["DRAFT WRITTEN SCOPE CONFIRMATION (For Client Reply / Email)"]
    if project_types:
        lines.append(f"Project Type(s): {', '.join(project_types)}")

    if has_manual_edits:
        lines.append("Note: This draft includes manual edits; please review all items before confirming.")

    lines.append("")
    lines.append("Confirmed Deliverables (Source-Backed):")
    if deliverables:
        for item in deliverables:
            req_refs = ", ".join(item.requirement_ids)
            source_note = " [manual edit]" if item.edit_provenance.source == "manual_edit" else ""
            lines.append(f"- {item.title}{source_note} ({req_refs}): {item.description}")
    else:
        lines.append("- To be confirmed")

    lines.append("")
    lines.append("Key Terms & Boundaries:")
    for key in (
        "timeline",
        "budget",
        "acceptance_criteria",
        "dependencies",
        "responsibilities",
        "exclusions",
        "revision_limits",
    ):
        sec = sections[key]
        label = _SECTION_LABELS[key]
        if key in conflicted_sections and sec.status != "Confirmed":
            lines.append(f"- {label}: To be confirmed (conflicting statements must be resolved)")
        elif sec.status == "To be confirmed":
            pending_estimate_quotes = [
                f'"{ev.quote}"'
                for p in pending_decisions
                if p.category == key and p.status == "Unclear"
                for rid in p.requirement_ids
                if rid in sec.requirement_ids
                for r in confirmation_pending_reqs
                if r.id == rid
                for ev in r.evidence
            ]
            if pending_estimate_quotes:
                preview = "; ".join(dict.fromkeys(pending_estimate_quotes[:2]))
                lines.append(
                    f"- {label}: To be confirmed (client-stated context, not a fixed commitment: {preview})"
                )
            else:
                lines.append(f"- {label}: To be confirmed")
        else:
            lines.append(f"- {label} ({sec.status}): {sec.value}")

    if pending_decisions:
        lines.append("")
        lines.append("Pending Decisions Before Kickoff:")
        for pnd in pending_decisions:
            q_ref = f" [Ref: {pnd.question_id}]" if pnd.question_id else ""
            lines.append(f"- {pnd.title}{q_ref}: {pnd.reason}")

    lines.append("")
    if confirmation_confirmed_reqs and not pending_decisions and not conflicted_sections:
        lines.append(
            "Sign-off: "
            + " ".join(_clean_sentence(r.description) for r in confirmation_confirmed_reqs)
        )
        status: BriefFieldStatus = "Confirmed"
    else:
        lines.append(
            "To confirm scope, please reply in writing confirming the deliverables above, resolving each pending decision, and naming the authorized approver."
        )
        status = "Partial"

    return BriefSection(
        value="\n".join(lines),
        status=status,
        requirement_ids=all_ids,
        edit_provenance=_derive_provenance(
            list(confirmation_confirmed_reqs) + list(confirmation_pending_reqs)
        ),
    )


def build_brief_and_checklists(
    requirements: List[RequirementItem],
    questions: List[ClarificationQuestion],
    *,
    contradictions: Optional[Sequence[ContradictionItem]] = None,
    critical_blockers: Optional[Sequence[CriticalBlocker]] = None,
    project_types: Optional[Sequence[str]] = None,
    manual_overrides: Optional[Dict[str, BriefSection]] = None,
    unsupported_candidates: Optional[Sequence[Any]] = None,
) -> Tuple[StructuredBrief, List[DeliverableItem], List[PendingDecisionItem]]:
    """Build the 12-section StructuredBrief, confirmed deliverables checklist, and pending decisions.

    Preserves the shared foundation signature:
        build_brief_and_checklists(requirements, questions)
    """
    conflicted_req_ids, conflicted_sections = _find_conflicted_requirement_ids(
        requirements, contradictions, questions
    )

    confirmed_by_section: Dict[str, List[RequirementItem]] = {k: [] for k in BRIEF_SECTION_ORDER}
    pending_by_section: Dict[str, List[RequirementItem]] = {k: [] for k in BRIEF_SECTION_ORDER}

    verified_confirmed: List[RequirementItem] = []
    pending_reqs: List[RequirementItem] = []

    for req in requirements:
        sec_key = _map_to_section(req.category)
        if _is_verified_confirmed(req, conflicted_req_ids):
            confirmed_by_section[sec_key].append(req)
            verified_confirmed.append(req)
        else:
            pending_by_section[sec_key].append(req)
            pending_reqs.append(req)

    # 1. Build core 11 brief sections (written_scope_confirmation generated after checklists).
    sections: Dict[str, BriefSection] = {}
    for sec_key in BRIEF_SECTION_ORDER:
        if sec_key == "written_scope_confirmation":
            continue
        sections[sec_key] = _build_section(
            sec_key,
            confirmed_by_section[sec_key],
            pending_by_section[sec_key],
            is_conflicted=(sec_key in conflicted_sections),
            all_confirmed_deliverables=verified_confirmed,
        )

    # Apply explicit manual overrides (preserving manual_edit provenance) without silently
    # converting them into AI/source-verified statements.
    if manual_overrides:
        for sec_key, override in manual_overrides.items():
            if sec_key in BRIEF_SECTION_ORDER and sec_key != "written_scope_confirmation":
                if override.edit_provenance.source != "manual_edit":
                    override = override.model_copy(
                        update={
                            "edit_provenance": override.edit_provenance.model_copy(
                                update={"source": "manual_edit"}
                            )
                        }
                    )
                sections[sec_key] = override

    # 2. Build confirmed deliverables checklist (STRICTLY verified Confirmed requirements).
    #    Split multi-feature items into individual actionable entries and deduplicate titles.
    deliverables: List[DeliverableItem] = []
    seen_deliverable_keys: Set[str] = set()
    for req in verified_confirmed:
        norm_cat = _normalize_category(req.category)
        if norm_cat not in _DELIVERABLE_CATEGORIES:
            continue
        for title, description in _split_actionable_deliverables(req):
            dedup_key = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
            if not dedup_key or dedup_key in seen_deliverable_keys:
                continue
            seen_deliverable_keys.add(dedup_key)
            deliverables.append(
                DeliverableItem(
                    id=f"DEL-{len(deliverables) + 1:03d}",
                    title=title,
                    description=description,
                    requirement_ids=[req.id],
                    status="Confirmed",
                    edit_provenance=req.edit_provenance.model_copy(),
                )
            )

    # 3. Build separate pending decisions list (Unclear, Missing, conflicted, or unverified).
    pending_decisions: List[PendingDecisionItem] = []
    for req in pending_reqs:
        pending_status = "Unclear" if req.status == "Unclear" else "Missing"
        if req.id in conflicted_req_ids:
            pending_status = "Unclear"
            reason = req.verification.flagged_reason or "Conflicting statements require client confirmation."
        elif req.status == "Confirmed" and not req.verification.quote_matched_exactly:
            # A Confirmed item that lacked exact quote verification must NEVER enter confirmed scope.
            pending_status = "Unclear"
            reason = "Supporting quotation could not be verified verbatim against the original request."
        else:
            reason = (
                req.verification.flagged_reason
                or req.clarification_needed
                or (
                    "Requires clarification before entering confirmed scope."
                    if req.status == "Unclear"
                    else "Not specified in the original client request."
                )
            )
            if req.status == "Unclear" and req.evidence:
                quote_snippet = req.evidence[0].quote.strip()
                if quote_snippet and quote_snippet.lower() not in reason.lower():
                    reason = (
                        f'Client-stated context (not confirmed): "{quote_snippet}". {reason}'
                    )
        pending_decisions.append(
            PendingDecisionItem(
                id=f"PND-{len(pending_decisions) + 1:03d}",
                title=_build_pending_title(req),
                category=_normalize_category(req.category),
                reason=reason,
                requirement_ids=[req.id],
                status=pending_status,
                question_id=_find_best_question_id(req, questions),
            )
        )

    # Surface unsupported extraction diagnostics as pending decisions without ever
    # promoting them to confirmed deliverables.
    for diag in unsupported_candidates or []:
        promoted = diag.get("promoted_to_confirmed", False) if isinstance(diag, dict) else getattr(diag, "promoted_to_confirmed", False)
        if promoted:
            continue
        diag_cat = diag.get("category", "scope") if isinstance(diag, dict) else getattr(diag, "category", "scope")
        diag_reason = diag.get("reason", "") if isinstance(diag, dict) else getattr(diag, "reason", "")
        diag_id = diag.get("id", "DIAG") if isinstance(diag, dict) else getattr(diag, "id", "DIAG")
        cat_norm = _normalize_category(str(diag_cat))
        q_match = next((q.id for q in questions if _normalize_category(q.category) == cat_norm), None)
        pending_decisions.append(
            PendingDecisionItem(
                id=f"PND-{len(pending_decisions) + 1:03d}",
                title=f"Verify Unconfirmed {_SECTION_LABELS.get(cat_norm, cat_norm.replace('_', ' ').title())} ({diag_id})",
                category=cat_norm,
                reason=str(diag_reason or "Could not verify verbatim support in the original request."),
                requirement_ids=[],
                status="Unclear",
                question_id=q_match,
            )
        )

    # 4. Build client-ready written_scope_confirmation section.
    has_manual_edits = any(
        s.edit_provenance.source == "manual_edit" for s in sections.values()
    ) or any(d.edit_provenance.source == "manual_edit" for d in deliverables)

    if manual_overrides and "written_scope_confirmation" in manual_overrides:
        override = manual_overrides["written_scope_confirmation"]
        if override.edit_provenance.source != "manual_edit":
            override = override.model_copy(
                update={
                    "edit_provenance": override.edit_provenance.model_copy(
                        update={"source": "manual_edit"}
                    )
                }
            )
        sections["written_scope_confirmation"] = override
    else:
        sections["written_scope_confirmation"] = _build_written_scope_confirmation(
            sections=sections,
            deliverables=deliverables,
            pending_decisions=pending_decisions,
            confirmation_confirmed_reqs=confirmed_by_section["written_scope_confirmation"],
            confirmation_pending_reqs=pending_reqs,
            project_types=project_types,
            conflicted_sections=conflicted_sections,
            has_manual_edits=has_manual_edits,
        )

    structured_brief = StructuredBrief(**sections)
    return structured_brief, deliverables, pending_decisions
