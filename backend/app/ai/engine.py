"""AI engine for BriefReady Stage-1 analysis (Owner: Kruthikha).

Preserves the shared foundation signatures:
- classify_project(request_text)
- extract_requirements(request_text, applicable_dimensions)

All returned items are unverified AI candidates intended for downstream
verification by EvidenceGuard, Contradiction Checker, and ScopeLens.
"""

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from pydantic import ValidationError

from app.ai.client import GeminiStructuredClient, format_safe_validation_errors
from app.ai.errors import AIValidationError
from app.ai.dimensions import (
    GENERAL_FALLBACK_PROJECT_TYPE,
    build_applicable_dimensions,
    deduplicate_project_types,
    evaluate_contextual_dimensions,
    find_cross_category_coverage,
    normalize_dimension_key,
    normalize_project_type,
)
from app.ai.prompts import (
    CLASSIFICATION_SYSTEM_INSTRUCTION,
    EXTRACTION_SYSTEM_INSTRUCTION,
    build_classification_prompt,
    build_extraction_prompt,
)
from app.ai.schemas import (
    CandidateAnalysisResult,
    CandidateClassificationOutput,
    CandidateContradiction,
    CandidateDimensionAssessment,
    CandidateExtractionOutput,
    CandidateExtractionResult,
    CandidateRequirement,
    UnresolvedContradictionCandidate,
    UnsupportedCandidateDiagnostic,
)
from app.config import get_settings
from app.schemas import (
    ApplicableDimension,
    ContradictionItem,
    EditProvenance,
    EvidenceQuote,
    ProjectComponent,
    RequirementItem,
    VerificationFlags,
)

_CANDIDATE_NOTE = (
    "Candidate AI extraction awaiting EvidenceGuard verification. "
    "Exact quotation matching checks string presence only and does not prove semantic correctness."
)

logger = logging.getLogger(__name__)
_VALID_STATUSES = {"Confirmed", "Unclear", "Missing"}


def _validate_request_text(request_text: str) -> str:
    if not isinstance(request_text, str) or not request_text.strip():
        raise ValueError("request_text must be a non-empty string.")
    max_chars = get_settings().max_request_chars
    if len(request_text) > max_chars:
        raise ValueError(f"request_text exceeds maximum allowed length of {max_chars} characters.")
    return request_text


@dataclass
class _QuoteLocationResult:
    located: List[EvidenceQuote] = field(default_factory=list)
    unmatched: List[str] = field(default_factory=list)
    normalised_quotes: List[str] = field(default_factory=list)
    ambiguous_exact_quotes: List[str] = field(default_factory=list)
    ambiguous_normalised_quotes: List[str] = field(default_factory=list)


def _normalise_whitespace_with_map(text: str) -> Tuple[str, List[int], List[int]]:
    """Collapse consecutive whitespace to single spaces while preserving original char spans.

    Returns (normalised_text, orig_starts, orig_ends) where orig_starts[k]..orig_ends[k]
    is the exact slice in `text` corresponding to normalised_text[k].
    """
    norm_chars: List[str] = []
    orig_starts: List[int] = []
    orig_ends: List[int] = []

    in_ws = False
    ws_start = 0

    for idx, ch in enumerate(text):
        if ch.isspace():
            if not in_ws:
                in_ws = True
                ws_start = idx
            continue

        if in_ws and norm_chars:
            norm_chars.append(" ")
            orig_starts.append(ws_start)
            orig_ends.append(idx)

        in_ws = False
        norm_chars.append(ch)
        orig_starts.append(idx)
        orig_ends.append(idx + 1)

    return "".join(norm_chars), orig_starts, orig_ends


def _find_all_occurrences(haystack: str, needle: str) -> List[int]:
    """Return all start indices (including overlaps) of needle in haystack."""
    positions: List[int] = []
    start = 0
    while True:
        idx = haystack.find(needle, start)
        if idx == -1:
            break
        positions.append(idx)
        start = idx + 1
    return positions


def _locate_quotes_detailed(request_text: str, raw_quotes: Sequence[str]) -> _QuoteLocationResult:
    """Locate quotes using exact substring matching first, then unambiguous whitespace-only fallback.

    Always returns the exact original source substring and character offsets (never
    reformatted AI wording). Does NOT perform fuzzy semantic matching or accept
    changed words, casing, or punctuation. Located quotes stay unverified for
    downstream EvidenceGuard validation.
    """
    result = _QuoteLocationResult()
    seen_spans: set[Tuple[int, int]] = set()
    norm_cache: Optional[Tuple[str, List[int], List[int]]] = None

    for raw in raw_quotes:
        quote = raw.strip() if isinstance(raw, str) else ""
        if not quote:
            continue

        # 1. Exact substring matching first.
        exact_positions = _find_all_occurrences(request_text, quote)
        if exact_positions:
            start = exact_positions[0]
            end = start + len(quote)
            if len(exact_positions) > 1:
                result.ambiguous_exact_quotes.append(quote)
            if (start, end) not in seen_spans:
                seen_spans.add((start, end))
                line_number = request_text[:start].count("\n") + 1
                result.located.append(
                    EvidenceQuote(
                        quote=request_text[start:end],
                        start_char=start,
                        end_char=end,
                        line_number=line_number,
                    )
                )
            continue

        # 2. Whitespace-normalised fallback only (never fuzzy/semantic).
        if norm_cache is None:
            norm_cache = _normalise_whitespace_with_map(request_text)
        norm_text, orig_starts, orig_ends = norm_cache
        norm_quote, _, _ = _normalise_whitespace_with_map(quote)

        if not norm_quote:
            result.unmatched.append(quote)
            continue

        norm_positions = _find_all_occurrences(norm_text, norm_quote)
        if not norm_positions:
            result.unmatched.append(quote)
            continue

        # Accept normalised matches ONLY when they map unambiguously to one original span.
        mapped_spans: List[Tuple[int, int]] = []
        seen_mapped: set[Tuple[int, int]] = set()
        for m_start in norm_positions:
            m_end = m_start + len(norm_quote)
            span = (orig_starts[m_start], orig_ends[m_end - 1])
            if span not in seen_mapped:
                seen_mapped.add(span)
                mapped_spans.append(span)

        if len(mapped_spans) > 1:
            result.unmatched.append(quote)
            result.ambiguous_normalised_quotes.append(quote)
            continue

        orig_start, orig_end = mapped_spans[0]
        result.normalised_quotes.append(quote)
        if (orig_start, orig_end) not in seen_spans:
            seen_spans.add((orig_start, orig_end))
            line_number = request_text[:orig_start].count("\n") + 1
            result.located.append(
                EvidenceQuote(
                    quote=request_text[orig_start:orig_end],
                    start_char=orig_start,
                    end_char=orig_end,
                    line_number=line_number,
                )
            )

    return result


def _locate_verbatim_quotes(request_text: str, raw_quotes: Sequence[str]) -> Tuple[List[EvidenceQuote], List[str]]:
    """Locate quotes in request_text without inventing offsets.

    Returns (located_quotes, unmatched_quotes). Located quotes remain unverified
    (quote_matched_exactly=False, semantic_verified=False) for EvidenceGuard.
    """
    detailed = _locate_quotes_detailed(request_text, raw_quotes)
    return detailed.located, detailed.unmatched


def _build_client(client: Optional[GeminiStructuredClient]) -> GeminiStructuredClient:
    return client if client is not None else GeminiStructuredClient()


def _normalize_components(
    request_text: str,
    classification: CandidateClassificationOutput,
) -> Tuple[List[str], bool, List[ProjectComponent]]:
    raw_names = list(classification.project_types) + [c.name for c in classification.components]
    canonical_types = deduplicate_project_types(raw_names)

    components_by_name: Dict[str, ProjectComponent] = {}
    for comp in classification.components:
        canonical = normalize_project_type(comp.name)
        located_evidence, _ = _locate_verbatim_quotes(request_text, comp.supporting_quotes)
        existing = components_by_name.get(canonical)
        if existing is None:
            components_by_name[canonical] = ProjectComponent(
                id="COMP-TEMP",
                name=canonical,
                confidence=round(float(comp.confidence), 3),
                evidence=located_evidence,
            )
        else:
            existing_spans = {(e.start_char, e.end_char) for e in existing.evidence}
            merged_evidence = list(existing.evidence)
            for ev in located_evidence:
                if (ev.start_char, ev.end_char) not in existing_spans:
                    merged_evidence.append(ev)
                    existing_spans.add((ev.start_char, ev.end_char))
            components_by_name[canonical] = ProjectComponent(
                id="COMP-TEMP",
                name=canonical,
                confidence=max(existing.confidence, round(float(comp.confidence), 3)),
                evidence=merged_evidence,
            )

    for pt in canonical_types:
        if pt not in components_by_name:
            components_by_name[pt] = ProjectComponent(
                id="COMP-TEMP",
                name=pt,
                confidence=0.5 if pt == GENERAL_FALLBACK_PROJECT_TYPE else 0.7,
                evidence=[],
            )

    ordered_names = [pt for pt in canonical_types if pt in components_by_name]
    for name in components_by_name:
        if name not in ordered_names:
            ordered_names.append(name)

    components: List[ProjectComponent] = []
    for idx, name in enumerate(ordered_names, start=1):
        comp = components_by_name[name]
        components.append(comp.model_copy(update={"id": f"COMP-{idx:02d}"}))

    project_types = [c.name for c in components]
    # Preserve fallback only if no specific components exist.
    if len(project_types) > 1 and GENERAL_FALLBACK_PROJECT_TYPE in project_types:
        components = [c for c in components if c.name != GENERAL_FALLBACK_PROJECT_TYPE]
        components = [c.model_copy(update={"id": f"COMP-{idx:02d}"}) for idx, c in enumerate(components, start=1)]
        project_types = [c.name for c in components]

    is_hybrid = len(project_types) >= 2
    return project_types, is_hybrid, components


_COMPOUND_AESTHETIC_PATTERN = re.compile(
    r"(?P<aesthetic>(?:look|feel|be)\s+(?:modern|clean|sleek|minimal(?:ist)?|attractive|stylish|professional|fresh))\s+and\s+(?P<platform>(?:works?|run|support|be\s+compatible)\s+(?:on\s+)?(?:desktop\s+and\s+mobile|mobile\s+and\s+desktop))",
    re.IGNORECASE,
)


def _split_compound_atomic_candidates(
    request_text: str,
    raw_requirements: Sequence[CandidateRequirement],
) -> List[CandidateRequirement]:
    """Deterministically split a clearly compound aesthetic+platform item into atomic candidates.

    Only splits when both sub-phrases exist verbatim inside the original client request,
    ensuring zero invented text or guessed wording.
    """
    expanded: List[CandidateRequirement] = []
    for req in raw_requirements:
        if req.status == "Missing" or len(req.supporting_quotes) != 1:
            expanded.append(req)
            continue

        source_quote = req.supporting_quotes[0]
        match = _COMPOUND_AESTHETIC_PATTERN.search(source_quote)
        if not match:
            expanded.append(req)
            continue

        aesthetic_phrase = match.group("aesthetic").strip()
        platform_phrase = match.group("platform").strip()

        # Verify both sub-phrases actually map into request_text verbatim or whitespace-normalised.
        aes_loc = _locate_quotes_detailed(request_text, [aesthetic_phrase]).located
        plat_loc = _locate_quotes_detailed(request_text, [platform_phrase]).located
        if not aes_loc or not plat_loc:
            expanded.append(req)
            continue

        expanded.append(
            CandidateRequirement(
                category="constraints",
                description=f"Visual design should {aesthetic_phrase}.",
                status="Unclear",
                supporting_quotes=[aes_loc[0].quote],
                component_names=list(req.component_names),
                ambiguity_reason=(
                    f"Subjective visual phrase '{aesthetic_phrase}' lacks measurable design criteria "
                    "or reference examples."
                ),
                clarification_needed="Share visual references, brand guidelines, or concrete design expectations.",
            )
        )
        expanded.append(
            CandidateRequirement(
                category="constraints",
                description=f"Must {platform_phrase}.",
                status="Confirmed",
                supporting_quotes=[plat_loc[0].quote],
                component_names=list(req.component_names),
                ambiguity_reason=None,
                clarification_needed=None,
            )
        )
    return expanded


def _normalize_requirements(
    request_text: str,
    applicable_dimensions: Sequence[ApplicableDimension],
    raw_requirements: Sequence[CandidateRequirement],
    *,
    initial_diagnostics: Optional[Sequence[UnsupportedCandidateDiagnostic]] = None,
) -> Tuple[List[RequirementItem], List[UnsupportedCandidateDiagnostic], Dict[str, List[str]]]:
    """Convert raw AI requirements into schema-compliant, unverified RequirementItems.

    Guarantees:
    - Stable deterministic IDs (REQ-001, REQ-002, ...)
    - Never sets quote_matched_exactly=True or semantic_verified=True
    - Deduplicates repeated identical candidate requirements.
    - Unsupported/unquoted Confirmed or Unclear candidates are NOT misclassified as
      Missing; they are recorded in unsupported_candidates diagnostics for review
      and never promoted to confirmed scope.
    - Allows relevant custom project-specific dimensions beyond predefined profiles.
    - Preserves cross-category partial evidence instead of declaring covered dimensions Missing.
    - Excludes non-applicable (required=False) dimensions from auto-generated Missing items.
    """
    dim_order: Dict[str, int] = {d.key: i for i, d in enumerate(applicable_dimensions)}
    dim_map: Dict[str, ApplicableDimension] = {d.key: d for d in applicable_dimensions}
    fallback_category = applicable_dimensions[0].key if applicable_dimensions else "scope"

    atomic_requirements = _split_compound_atomic_candidates(request_text, raw_requirements)

    normalized_candidates: List[Tuple[int, int, CandidateRequirement]] = []
    for idx, req in enumerate(atomic_requirements):
        key = normalize_dimension_key(req.category)
        if not key:
            key = fallback_category
        # Keep custom dimension keys intact if already registered in applicable_dimensions
        # or valid snake_case beyond predefined profiles.
        req = req.model_copy(update={"category": key})
        normalized_candidates.append((dim_order.get(key, len(dim_order)), idx, req))

    normalized_candidates.sort(key=lambda item: (item[0], item[1]))

    items: List[RequirementItem] = []
    diagnostics: List[UnsupportedCandidateDiagnostic] = list(initial_diagnostics or [])
    req_components: Dict[str, List[str]] = {}
    categories_with_activity: set[str] = set()
    for diag in diagnostics:
        if diag.diagnostic_type == "unsupported_quote_candidate":
            categories_with_activity.add(diag.category)

    # Deduplicate repeated identical AI candidate requirements while merging component tags.
    deduped_candidates: List[Tuple[int, int, CandidateRequirement]] = []
    seen_candidate_idx: Dict[Tuple[str, str, str, Tuple[str, ...]], int] = {}
    for order_idx, orig_idx, req in normalized_candidates:
        norm_desc = " ".join(req.description.lower().split())
        norm_quotes = tuple(sorted(q.strip() for q in req.supporting_quotes if isinstance(q, str) and q.strip()))
        dedup_key = (req.category, req.status, norm_desc, norm_quotes)
        existing_pos = seen_candidate_idx.get(dedup_key)
        if existing_pos is not None:
            prev_order, prev_orig, prev_req = deduped_candidates[existing_pos]
            merged_comps = list(dict.fromkeys(list(prev_req.component_names) + list(req.component_names)))
            deduped_candidates[existing_pos] = (
                prev_order,
                prev_orig,
                prev_req.model_copy(update={"component_names": merged_comps}),
            )
            continue
        seen_candidate_idx[dedup_key] = len(deduped_candidates)
        deduped_candidates.append((order_idx, orig_idx, req))

    # Track pending grounded/missing entries so IDs stay contiguous and sorted by dimension.
    staged: List[Tuple[int, int, RequirementItem, List[str]]] = []

    for order_idx, orig_idx, req in deduped_candidates:
        quote_result = _locate_quotes_detailed(request_text, req.supporting_quotes)
        located = quote_result.located
        unmatched = quote_result.unmatched
        status = req.status
        reasons: List[str] = []
        clarification = req.clarification_needed

        if req.ambiguity_reason:
            reasons.append(req.ambiguity_reason)

        if quote_result.normalised_quotes:
            reasons.append(
                "Candidate quote located via whitespace-normalised matching (original source slice retained); "
                "awaiting EvidenceGuard verification."
            )

        if quote_result.ambiguous_exact_quotes:
            reasons.append(
                "Exact quote occurs multiple times in client request; source position is ambiguous "
                "and requires EvidenceGuard disambiguation."
            )

        if status in ("Confirmed", "Unclear") and not located:
            diag_id = f"DIAG-{len(diagnostics) + 1:03d}"
            if quote_result.ambiguous_normalised_quotes:
                diag_reason = (
                    f"Extraction/evidence failure: AI emitted '{status}' candidate whose whitespace-normalised "
                    "quote maps ambiguously to multiple locations in client request. Not classified as Missing "
                    "and never promoted to confirmed scope; requires downstream review."
                )
            else:
                diag_reason = (
                    f"Extraction/evidence failure: AI emitted '{status}' candidate without any verbatim "
                    "or unambiguously whitespace-normalised matching quote in client request. Not classified "
                    "as Missing and never promoted to confirmed scope; requires downstream review."
                )
            diagnostics.append(
                UnsupportedCandidateDiagnostic(
                    id=diag_id,
                    diagnostic_type="unsupported_quote_candidate",
                    category=req.category,
                    description=req.description.strip(),
                    original_status=status,
                    cited_quotes=[q.strip() for q in req.supporting_quotes if isinstance(q, str) and q.strip()],
                    component_names=[normalize_project_type(name) for name in req.component_names],
                    reason=diag_reason,
                )
            )
            categories_with_activity.add(req.category)
            continue

        if status in ("Confirmed", "Unclear") and unmatched:
            diag_id = f"DIAG-{len(diagnostics) + 1:03d}"
            if quote_result.ambiguous_normalised_quotes:
                partial_reason = (
                    "One or more AI-cited quotes were omitted because they either did not match verbatim "
                    "or mapped ambiguously across multiple whitespace-normalised locations; grounded quote(s) "
                    f"retained for downstream review ({diag_id})."
                )
            else:
                partial_reason = (
                    "One or more AI-cited quotes could not be matched verbatim and were omitted; "
                    f"grounded quote(s) retained for downstream review ({diag_id})."
                )
            diagnostics.append(
                UnsupportedCandidateDiagnostic(
                    id=diag_id,
                    diagnostic_type="partial_unmatched_quote",
                    category=req.category,
                    description=req.description.strip(),
                    original_status=status,
                    cited_quotes=unmatched,
                    component_names=[normalize_project_type(name) for name in req.component_names],
                    reason=partial_reason,
                )
            )
            reasons.append(
                f"One or more AI-cited quotes could not be unambiguously matched and were omitted ({diag_id})."
            )

        if status == "Missing":
            located = []
            if not reasons:
                reasons.append("No supporting statement found in client request.")

        categories_with_activity.add(req.category)
        item = RequirementItem(
            id="REQ-TEMP",
            category=req.category,
            description=req.description.strip(),
            status=status,
            evidence=located,
            verification=VerificationFlags(
                quote_matched_exactly=False,
                semantic_verified=False,
                flagged_reason=" ".join(reasons) if reasons else None,
                note=_CANDIDATE_NOTE,
            ),
            clarification_needed=clarification,
            edit_provenance=EditProvenance(source="ai_extracted"),
        )
        comp_names = [normalize_project_type(name) for name in req.component_names] if req.component_names else []
        staged.append((order_idx, orig_idx, item, comp_names))

    # Assign stable temporary references for grounded items so cross-category coverage
    # can accurately reference covering requirement IDs after final sorting.
    staged.sort(key=lambda entry: (entry[0], entry[1]))
    grounded_preview: List[RequirementItem] = []
    for seq, (_, _, item, _) in enumerate(staged, start=1):
        grounded_preview.append(item.model_copy(update={"id": f"PREVIEW-{seq:03d}"}))

    # For required dimensions with no direct item and no extraction diagnostic:
    # - If another grounded requirement already provides partial evidence, emit an Unclear
    #   partial-coverage item citing those verbatim quotes (never falsely Missing or Confirmed).
    # - Otherwise emit a Missing item ONLY because dim.required is True.
    for dim in applicable_dimensions:
        if not dim.required or dim.key in categories_with_activity:
            continue

        covering = find_cross_category_coverage(dim.key, grounded_preview)
        if covering:
            merged_quotes: List[EvidenceQuote] = []
            seen_spans: set[Tuple[int, int]] = set()
            for cov in covering:
                for ev in cov.evidence:
                    span = (ev.start_char, ev.end_char)
                    if span not in seen_spans:
                        seen_spans.add(span)
                        merged_quotes.append(ev)
            if merged_quotes:
                cov_cats = ", ".join(dict.fromkeys(c.category.replace("_", " ") for c in covering))
                partial_item = RequirementItem(
                    id="REQ-TEMP",
                    category=dim.key,
                    description=(
                        f"Partially covered by existing {cov_cats} evidence; "
                        f"remaining {dim.label} details still require client confirmation."
                    ),
                    status="Unclear",
                    evidence=merged_quotes,
                    verification=VerificationFlags(
                        quote_matched_exactly=False,
                        semantic_verified=False,
                        flagged_reason=(
                            f"Cross-category partial coverage from {cov_cats} statement(s); "
                            "dimension is neither completely absent nor fully confirmed."
                        ),
                        note=_CANDIDATE_NOTE,
                    ),
                    clarification_needed=(
                        f"Confirm any remaining unspecified details for {dim.label} beyond what is already stated."
                    ),
                    edit_provenance=EditProvenance(source="ai_extracted"),
                )
                staged.append((dim_order[dim.key], len(atomic_requirements) + dim_order[dim.key], partial_item, []))
                continue

        missing_item = RequirementItem(
            id="REQ-TEMP",
            category=dim.key,
            description=f"No explicit client requirement stated for {dim.label}.",
            status="Missing",
            evidence=[],
            verification=VerificationFlags(
                quote_matched_exactly=False,
                semantic_verified=False,
                flagged_reason="Dimension absent from client request.",
                note=_CANDIDATE_NOTE,
            ),
            clarification_needed=f"Clarify client expectations for {dim.label}.",
            edit_provenance=EditProvenance(source="ai_extracted"),
        )
        staged.append((dim_order[dim.key], len(atomic_requirements) + dim_order[dim.key], missing_item, []))

    staged.sort(key=lambda entry: (entry[0], entry[1]))

    for seq, (_, _, item, comp_names) in enumerate(staged, start=1):
        req_id = f"REQ-{seq:03d}"
        items.append(item.model_copy(update={"id": req_id}))
        if comp_names:
            req_components[req_id] = comp_names

    return items, diagnostics, req_components


def _spans_overlap(a: EvidenceQuote, b: EvidenceQuote) -> bool:
    return a.start_char < b.end_char and b.start_char < a.end_char


def _link_contradiction_requirements(
    conflict_evidence: Sequence[EvidenceQuote],
    requirements: Sequence[RequirementItem],
) -> List[str]:
    """Return distinct grounded requirement IDs whose evidence spans overlap conflict quotes.

    Never attaches unrelated requirement IDs or Missing items.
    """
    if not conflict_evidence:
        return []

    linked: List[str] = []
    for req in requirements:
        if req.status == "Missing" or not req.evidence:
            continue
        # Do not link contradictions to synthetic cross-category partial-coverage items.
        if req.description.startswith("Partially covered by "):
            continue
        if any(_spans_overlap(con_ev, req_ev) for con_ev in conflict_evidence for req_ev in req.evidence):
            if req.id not in linked:
                linked.append(req.id)
    return linked


def _normalize_contradictions(
    request_text: str,
    raw_contradictions: Sequence[CandidateContradiction],
    requirements: Sequence[RequirementItem],
) -> Tuple[List[ContradictionItem], List[UnresolvedContradictionCandidate]]:
    """Convert AI-surfaced potential contradictions without fabricating requirement links."""
    linked_results: List[ContradictionItem] = []
    unresolved_results: List[UnresolvedContradictionCandidate] = []

    for conflict in raw_contradictions:
        quote_result = _locate_quotes_detailed(request_text, conflict.supporting_quotes)
        located = quote_result.located
        unmatched = quote_result.unmatched
        linked_ids = _link_contradiction_requirements(located, requirements)

        if len(linked_ids) >= 2:
            linked_results.append(
                ContradictionItem(
                    id=f"CON-{len(linked_results) + 1:03d}",
                    requirement_ids=linked_ids,
                    description=conflict.description.strip(),
                    severity=conflict.severity,
                    evidence=located,
                    verified=False,
                    resolution_status="Needs Client Review",
                )
            )
            continue

        if not located:
            if quote_result.ambiguous_normalised_quotes:
                reason = (
                    "Supporting conflict quote(s) mapped ambiguously to multiple whitespace-normalised "
                    "locations in client request; preserved as an unresolved candidate without linking "
                    "unrelated requirements."
                )
            else:
                reason = (
                    "Supporting conflict quotes could not be matched verbatim in client request; "
                    "preserved as an unresolved candidate without linking unrelated requirements."
                )
        elif len(linked_ids) == 1:
            reason = (
                f"All matched conflict quotes map to a single grounded requirement ({linked_ids[0]}); "
                "shared ContradictionItem requires >=2 distinct requirement_ids. Preserved without "
                "attaching unrelated requirements."
            )
        else:
            reason = (
                "Matched conflict quotes did not overlap >=2 distinct grounded requirements; "
                "preserved as an unresolved candidate for downstream contradiction validation."
            )

        unresolved_results.append(
            UnresolvedContradictionCandidate(
                id=f"CON-U{len(unresolved_results) + 1:03d}",
                description=conflict.description.strip(),
                severity=conflict.severity,
                requirement_categories=[c.strip() for c in conflict.requirement_categories if c.strip()],
                linked_requirement_ids=linked_ids,
                evidence=located,
                unmatched_quotes=unmatched,
                verified=False,
                resolution_status="Unresolved Candidate",
                reason=reason,
            )
        )

    return linked_results, unresolved_results


def classify_project(
    request_text: str,
    *,
    client: Optional[GeminiStructuredClient] = None,
) -> Tuple[List[str], bool, List[ProjectComponent], List[ApplicableDimension]]:
    """Classify project type(s), detect hybrid scope, and select applicable dimensions.

    Preserves the existing foundation signature while allowing optional client injection
    for mocked tests.
    """
    validated_text = _validate_request_text(request_text)
    gemini_client = _build_client(client)

    classification = gemini_client.generate_structured(
        prompt=build_classification_prompt(validated_text),
        system_instruction=CLASSIFICATION_SYSTEM_INSTRUCTION,
        response_schema=CandidateClassificationOutput,
    )
    project_types, is_hybrid, components = _normalize_components(validated_text, classification)
    applicable_dimensions = build_applicable_dimensions(project_types)
    return project_types, is_hybrid, components, applicable_dimensions


def _parse_extraction_payload(
    raw_text: str,
    applicable_dimensions: Sequence[ApplicableDimension],
) -> Tuple[
    List[CandidateRequirement],
    List[CandidateContradiction],
    List[CandidateDimensionAssessment],
    List[UnsupportedCandidateDiagnostic],
]:
    """Parse Gemini extraction JSON strictly per item, isolating blank/invalid candidates.

    Never weakens CandidateRequirement validation (min_length=1 remains enforced) and
    never fabricates replacement descriptions or evidence. Invalid entries with empty
    or whitespace-only descriptions are recorded as UnsupportedCandidateDiagnostic
    records (diagnostic_type='invalid_empty_description') while valid items proceed.
    """
    try:
        strict_output = CandidateExtractionOutput.model_validate_json(raw_text)
        return (
            strict_output.requirements,
            strict_output.potential_contradictions,
            strict_output.dimension_assessments,
            [],
        )
    except ValidationError as strict_exc:
        logger.warning(
            "CandidateExtractionOutput strict validation failed; attempting per-item isolation: %s",
            format_safe_validation_errors(strict_exc),
        )

    try:
        payload: Any = json.loads(raw_text)
    except json.JSONDecodeError:
        raise AIValidationError(
            "Gemini returned non-JSON structured output for CandidateExtractionOutput."
        ) from None

    if not isinstance(payload, dict):
        raise AIValidationError(
            "Gemini returned invalid top-level structure for CandidateExtractionOutput (expected JSON object)."
        )

    raw_reqs = payload.get("requirements")
    if raw_reqs is None:
        raw_reqs = []
    if not isinstance(raw_reqs, list):
        raise AIValidationError(
            "Gemini returned invalid 'requirements' field for CandidateExtractionOutput (expected JSON array)."
        )

    raw_cons = payload.get("potential_contradictions")
    if raw_cons is None:
        raw_cons = []
    if not isinstance(raw_cons, list):
        raise AIValidationError(
            "Gemini returned invalid 'potential_contradictions' field for CandidateExtractionOutput (expected JSON array)."
        )

    valid_dim_keys = {d.key for d in applicable_dimensions}
    fallback_category = applicable_dimensions[0].key if applicable_dimensions else "scope"

    valid_requirements: List[CandidateRequirement] = []
    diagnostics: List[UnsupportedCandidateDiagnostic] = []

    for idx, entry in enumerate(raw_reqs):
        if not isinstance(entry, dict):
            diag_id = f"DIAG-{len(diagnostics) + 1:03d}"
            diagnostics.append(
                UnsupportedCandidateDiagnostic(
                    id=diag_id,
                    diagnostic_type="invalid_empty_description",
                    category=fallback_category,
                    description="",
                    original_status="Unclear",
                    cited_quotes=[],
                    component_names=[],
                    reason=(
                        f"Invalid extraction candidate at requirements[{idx}]: expected object, "
                        f"received {type(entry).__name__}. Rejected without fabricating replacement data."
                    ),
                )
            )
            continue

        try:
            valid_requirements.append(CandidateRequirement.model_validate(entry))
            continue
        except ValidationError as item_exc:
            raw_cat = entry.get("category")
            cat = raw_cat.strip() if isinstance(raw_cat, str) and raw_cat.strip() else fallback_category
            if cat not in valid_dim_keys:
                cat = fallback_category

            raw_status = entry.get("status")
            status = raw_status if raw_status in _VALID_STATUSES else "Unclear"

            raw_quotes = entry.get("supporting_quotes")
            cited_quotes = (
                [q.strip() for q in raw_quotes if isinstance(q, str) and q.strip()]
                if isinstance(raw_quotes, list)
                else []
            )

            raw_comps = entry.get("component_names")
            comp_names = (
                [normalize_project_type(name) for name in raw_comps if isinstance(name, str) and name.strip()]
                if isinstance(raw_comps, list)
                else []
            )

            raw_desc = entry.get("description")
            is_blank_desc = not isinstance(raw_desc, str) or not raw_desc.strip()
            diag_id = f"DIAG-{len(diagnostics) + 1:03d}"

            if is_blank_desc:
                reason = (
                    f"Invalid extraction candidate at requirements[{idx}]: Gemini emitted an empty or "
                    "whitespace-only description. Preserved as a diagnostic without fabricating a "
                    "replacement description; never promoted to confirmed scope."
                )
            else:
                reason = (
                    f"Invalid extraction candidate at requirements[{idx}]: "
                    f"{format_safe_validation_errors(item_exc)}. Preserved without promoting to confirmed scope."
                )

            diagnostics.append(
                UnsupportedCandidateDiagnostic(
                    id=diag_id,
                    diagnostic_type="invalid_empty_description",
                    category=cat,
                    description=raw_desc.strip() if isinstance(raw_desc, str) else "",
                    original_status=status,  # type: ignore[arg-type]
                    cited_quotes=cited_quotes,
                    component_names=comp_names,
                    reason=reason,
                )
            )

    valid_contradictions: List[CandidateContradiction] = []
    for idx, entry in enumerate(raw_cons):
        if not isinstance(entry, dict):
            continue
        try:
            valid_contradictions.append(CandidateContradiction.model_validate(entry))
        except ValidationError as con_exc:
            logger.warning(
                "Skipping invalid contradiction candidate at potential_contradictions[%d]: %s",
                idx,
                format_safe_validation_errors(con_exc),
            )

    valid_assessments: List[CandidateDimensionAssessment] = []
    raw_assessments = payload.get("dimension_assessments")
    if isinstance(raw_assessments, list):
        for idx, entry in enumerate(raw_assessments):
            if not isinstance(entry, dict):
                continue
            try:
                valid_assessments.append(CandidateDimensionAssessment.model_validate(entry))
            except ValidationError as assess_exc:
                logger.warning(
                    "Skipping invalid dimension assessment at dimension_assessments[%d]: %s",
                    idx,
                    format_safe_validation_errors(assess_exc),
                )

    return valid_requirements, valid_contradictions, valid_assessments, diagnostics


def extract_requirements_bundle(
    request_text: str,
    applicable_dimensions: List[ApplicableDimension],
    *,
    client: Optional[GeminiStructuredClient] = None,
) -> CandidateExtractionResult:
    """Extract unverified candidate requirements and potential contradictions."""
    validated_text = _validate_request_text(request_text)
    if not applicable_dimensions:
        applicable_dimensions = build_applicable_dimensions([GENERAL_FALLBACK_PROJECT_TYPE])

    gemini_client = _build_client(client)
    prompt = build_extraction_prompt(validated_text, applicable_dimensions)

    # Bounded retry on structurally malformed top-level JSON payloads while
    # isolating individual blank-description requirement items cleanly.
    raw_requirements: List[CandidateRequirement] = []
    raw_contradictions: List[CandidateContradiction] = []
    raw_assessments: List[CandidateDimensionAssessment] = []
    parse_diagnostics: List[UnsupportedCandidateDiagnostic] = []

    attempt = 0
    while True:
        raw_text = gemini_client.generate_json_text(
            prompt=prompt,
            system_instruction=EXTRACTION_SYSTEM_INSTRUCTION,
            response_schema=CandidateExtractionOutput,
        )
        try:
            (
                raw_requirements,
                raw_contradictions,
                raw_assessments,
                parse_diagnostics,
            ) = _parse_extraction_payload(
                raw_text,
                applicable_dimensions,
            )
            break
        except AIValidationError:
            if attempt < min(1, gemini_client.max_retries):
                attempt += 1
                logger.warning(
                    "Retrying Gemini extraction after top-level validation error (attempt %d).",
                    attempt + 1,
                )
                continue
            raise

    effective_dimensions = evaluate_contextual_dimensions(
        validated_text,
        applicable_dimensions,
        [r.category for r in raw_requirements],
        raw_assessments,
    )

    requirements, unsupported_candidates, req_components = _normalize_requirements(
        validated_text,
        effective_dimensions,
        raw_requirements,
        initial_diagnostics=parse_diagnostics,
    )
    contradictions, unresolved_contradictions = _normalize_contradictions(
        validated_text,
        raw_contradictions,
        requirements,
    )

    # Annotate ONLY genuinely linked requirements with candidate contradiction pointers.
    if contradictions or unresolved_contradictions:
        contradiction_notes: Dict[str, List[str]] = {}
        for con in contradictions:
            for req_id in con.requirement_ids:
                contradiction_notes.setdefault(req_id, []).append(con.id)
        for uncon in unresolved_contradictions:
            for req_id in uncon.linked_requirement_ids:
                contradiction_notes.setdefault(req_id, []).append(uncon.id)
        updated: List[RequirementItem] = []
        for req in requirements:
            con_ids = contradiction_notes.get(req.id)
            if con_ids:
                note = f"Potential contradiction flagged for review: {', '.join(con_ids)}."
                existing_reason = req.verification.flagged_reason
                combined_reason = f"{existing_reason} {note}".strip() if existing_reason else note
                req = req.model_copy(
                    update={
                        "verification": req.verification.model_copy(
                            update={"flagged_reason": combined_reason}
                        )
                    }
                )
            updated.append(req)
        requirements = updated

    return CandidateExtractionResult(
        requirements=requirements,
        potential_contradictions=contradictions,
        unresolved_contradictions=unresolved_contradictions,
        unsupported_candidates=unsupported_candidates,
        effective_dimensions=effective_dimensions,
        model_name=gemini_client.model_name,
        requirement_components=req_components,
    )


def extract_requirements(
    request_text: str,
    applicable_dimensions: List[ApplicableDimension],
    *,
    client: Optional[GeminiStructuredClient] = None,
) -> List[RequirementItem]:
    """Extract Confirmed, Unclear, and Missing requirements with source quotations.

    Preserves the existing foundation signature while allowing optional client injection
    for mocked tests.
    """
    bundle = extract_requirements_bundle(
        request_text,
        applicable_dimensions,
        client=client,
    )
    return bundle.requirements


def analyze_request_candidates(
    request_text: str,
    *,
    client: Optional[GeminiStructuredClient] = None,
) -> CandidateAnalysisResult:
    """Convenience entry point running Stage-1 classification and extraction together."""
    gemini_client = _build_client(client)
    project_types, is_hybrid, components, applicable_dimensions = classify_project(
        request_text,
        client=gemini_client,
    )
    bundle = extract_requirements_bundle(
        request_text,
        applicable_dimensions,
        client=gemini_client,
    )
    return CandidateAnalysisResult(
        project_types=project_types,
        is_hybrid=is_hybrid,
        components=components,
        applicable_dimensions=bundle.effective_dimensions or applicable_dimensions,
        requirements=bundle.requirements,
        potential_contradictions=bundle.potential_contradictions,
        unresolved_contradictions=bundle.unresolved_contradictions,
        unsupported_candidates=bundle.unsupported_candidates,
        model_name=bundle.model_name,
        requirement_components=bundle.requirement_components,
    )
