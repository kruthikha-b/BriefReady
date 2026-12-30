"""EvidenceGuard — deterministic evidence verification service (Owner: Charitha).

Verifies supporting quotations and character offsets against original_request_text
without inventing evidence or mutating the client's original text.

Core invariants:
- Exact quotation matching verifies string presence ONLY; it is NOT proof of
  semantic correctness (quote_matched_exactly != semantic_verified).
- Unsupported claims and ungrounded quotes must never remain Confirmed.
- Duplicate/ambiguous quote positions are explicitly flagged while preserving
  source text and offsets.
- Manual edit provenance (edit_provenance) is preserved verbatim.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.schemas import (
    EvidenceQuote,
    ProjectComponent,
    RequirementItem,
    UnsupportedCandidateReview,
    VerificationFlags,
)

_DEFAULT_NOTE = (
    "Exact quotation matching checks string presence only and does not prove semantic correctness."
)

_RELEVANCE_STOPWORDS: Set[str] = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "can", "could",
    "do", "does", "for", "from", "has", "have", "in", "into", "is", "it", "its",
    "may", "might", "must", "need", "needs", "not", "of", "on", "or", "our", "out",
    "should", "so", "stated", "such", "that", "the", "their", "them", "then", "there",
    "these", "this", "to", "using", "via", "was", "we", "were", "will", "with", "would",
    "your", "include", "included", "including", "require", "required", "requires",
    "requirement", "client", "project", "application", "system", "platform", "build",
    "create", "develop", "implement", "support", "provide", "allow", "enable", "make",
}

_CATEGORY_CUE_TOKENS: Dict[str, Set[str]] = {
    "budget": {"budget", "cost", "price", "usd", "eur", "gbp", "inr", "dollar", "cap", "flexible", "funding", "fee"},
    "timeline": {"week", "weeks", "day", "days", "month", "months", "year", "deadline", "launch", "target", "schedule", "asap", "date"},
    "payment_tax_checkout": {"stripe", "paypal", "checkout", "payment", "pay", "billing", "card", "tax", "refund", "invoice", "usd"},
    "catalog_inventory": {"stock", "inventory", "catalog", "product", "products", "sku", "category", "variant"},
    "shipping_fulfillment": {"ship", "shipping", "delivery", "pickup", "fulfill", "fulfil", "carrier", "tracking", "return"},
    "content_assets": {"photo", "photos", "image", "images", "logo", "copy", "content", "video", "asset", "assets", "brand"},
    "metrics_kpis": {"sales", "revenue", "churn", "metric", "metrics", "kpi", "total", "totals", "analytics", "active", "conversion"},
    "responsive_browsers": {"desktop", "mobile", "tablet", "responsive", "browser", "chrome", "safari", "firefox", "edge"},
    "target_platforms_os": {"ios", "android", "iphone", "ipad", "flutter", "react", "native"},
    "data_sources_pipelines": {"postgres", "postgresql", "mysql", "mongo", "database", "csv", "sheet", "sheets", "api"},
}

_MONEY_NUM_PATTERN = re.compile(
    r"(?:[\$€£₹]\s*(\d[\d,]*(?:\.\d+)?)\s*([kKmM])?)|(\d[\d,]*(?:\.\d+)?)\s*([kKmM])?\s*(?:USD|EUR|GBP|INR)\b",
    re.IGNORECASE,
)
_DURATION_NUM_PATTERN = re.compile(r"\b(\d+(?:\.\d+)?)\s*(days?|weeks?|months?|years?)\b", re.IGNORECASE)


def _extract_money_magnitudes(text: str) -> Set[float]:
    vals: Set[float] = set()
    for m in _MONEY_NUM_PATTERN.finditer(text or ""):
        num_str = (m.group(1) or m.group(3) or "").replace(",", "")
        mult = (m.group(2) or m.group(4) or "").lower()
        if not num_str:
            continue
        try:
            v = float(num_str)
        except ValueError:
            continue
        if mult == "k":
            v *= 1000.0
        elif mult == "m":
            v *= 1_000_000.0
        vals.add(round(v, 2))
    return vals


def _extract_duration_pairs(text: str) -> Set[Tuple[float, str]]:
    pairs: Set[Tuple[float, str]] = set()
    for m in _DURATION_NUM_PATTERN.finditer(text or ""):
        try:
            n = round(float(m.group(1)), 2)
        except ValueError:
            continue
        unit = m.group(2).lower().rstrip("s")
        pairs.add((n, unit))
    return pairs


def _content_tokens(text: str) -> Set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) >= 3 and w not in _RELEVANCE_STOPWORDS}


def _tokens_match(desc_tok: str, quote_tokens: Set[str]) -> bool:
    if desc_tok in quote_tokens:
        return True
    if len(desc_tok) >= 4:
        prefix = desc_tok[:4]
        return any(q.startswith(prefix) or desc_tok.startswith(q[:4]) for q in quote_tokens if len(q) >= 4)
    return False


def _check_evidence_relevance(
    req: RequirementItem,
    verified_quotes: Sequence[EvidenceQuote],
) -> Optional[str]:
    """Deterministic relevance guard checking whether cited quotes appear to support the claim.

    Does NOT prove semantic correctness; only flags clear numeric or topical mismatches
    so irrelevant exact quotes cannot carry unsupported claims into confirmed scope.
    """
    if req.edit_provenance.source == "manual_edit":
        return None
    if not verified_quotes or req.status == "Missing":
        return None
    if req.description.startswith("Partially covered by "):
        return None

    combined_quote = " ".join(ev.quote for ev in verified_quotes)
    desc = req.description or ""

    # 1. Explicit monetary values asserted in description must appear in cited quotes.
    desc_money = _extract_money_magnitudes(desc)
    if desc_money:
        quote_money = _extract_money_magnitudes(combined_quote)
        missing_money = desc_money - quote_money
        if missing_money:
            return (
                "Evidence relevance mismatch: requirement description states a monetary figure "
                "not present in the cited quotation(s); exact string match does not prove semantic support."
            )

    # 2. Explicit durations asserted in description must appear in cited quotes.
    desc_durs = _extract_duration_pairs(desc)
    if desc_durs:
        quote_durs = _extract_duration_pairs(combined_quote)
        missing_durs = desc_durs - quote_durs
        if missing_durs:
            return (
                "Evidence relevance mismatch: requirement description states a duration "
                "not present in the cited quotation(s); exact string match does not prove semantic support."
            )

    # 3. Lexical / category-cue overlap guard against totally unrelated verbatim quotes.
    desc_tokens = _content_tokens(desc)
    quote_tokens = _content_tokens(combined_quote)
    if len(desc_tokens) >= 3 and quote_tokens:
        has_token_overlap = any(_tokens_match(tok, quote_tokens) for tok in desc_tokens)
        cat_cues = _CATEGORY_CUE_TOKENS.get(req.category, set())
        has_cat_cue = bool(cat_cues and (quote_tokens & cat_cues))
        if not has_token_overlap and not has_cat_cue:
            return (
                "Evidence relevance mismatch: cited quotation matches original text verbatim, "
                "but shares no key terms with the requirement claim; human semantic review required."
            )

    return None


@dataclass
class EvidenceGuardResult:
    """Typed output produced by guard_evidence_bundle for pipeline orchestration."""

    requirements: List[RequirementItem] = field(default_factory=list)
    unsupported_candidates: List[UnsupportedCandidateReview] = field(default_factory=list)
    components: List[ProjectComponent] = field(default_factory=list)
    flagged_count: int = 0
    downgraded_count: int = 0


def _line_number_at(text: str, char_index: int) -> int:
    """Return 1-indexed line number for a valid character offset in text."""
    return text[:char_index].count("\n") + 1


def _find_all_occurrences(haystack: str, needle: str) -> List[int]:
    """Return all start indices (including overlaps) of needle in haystack."""
    if not needle:
        return []
    positions: List[int] = []
    start = 0
    while True:
        idx = haystack.find(needle, start)
        if idx == -1:
            break
        positions.append(idx)
        start = idx + 1
    return positions


def _normalise_whitespace_with_map(text: str) -> Tuple[str, List[int], List[int]]:
    """Collapse consecutive whitespace to single spaces while tracking original char spans."""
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


def _find_unambiguous_whitespace_span(text: str, quote: str) -> Tuple[Optional[Tuple[int, int]], bool]:
    """Attempt whitespace-only lookup (never fuzzy/case/punctuation matching).

    Returns (span_or_none, was_ambiguous).
    """
    norm_text, orig_starts, orig_ends = _normalise_whitespace_with_map(text)
    norm_quote, _, _ = _normalise_whitespace_with_map(quote)
    if not norm_quote:
        return None, False

    positions = _find_all_occurrences(norm_text, norm_quote)
    if not positions:
        return None, False

    unique_spans: List[Tuple[int, int]] = []
    seen: Set[Tuple[int, int]] = set()
    for pos in positions:
        end_pos = pos + len(norm_quote)
        span = (orig_starts[pos], orig_ends[end_pos - 1])
        if span not in seen:
            seen.add(span)
            unique_spans.append(span)

    if len(unique_spans) > 1:
        return None, True
    return unique_spans[0], False


def _append_reason(existing: Optional[str], addition: str) -> str:
    """Append a verification note without duplicating an identical message."""
    clean_add = addition.strip()
    if not clean_add:
        return (existing or "").strip()
    if not existing or not existing.strip():
        return clean_add
    if clean_add.lower() in existing.lower():
        return existing.strip()
    return f"{existing.strip()} {clean_add}".strip()


def _verify_single_quote(
    original_request_text: str,
    ev: EvidenceQuote,
) -> Tuple[Optional[EvidenceQuote], bool, bool, List[str]]:
    """Verify one EvidenceQuote against original_request_text.

    Returns (verified_quote_or_none, exact_matched, is_ambiguous, notes).
    - verified_quote_or_none is None ONLY when the supplied span is out of bounds
      and cannot be unambiguously relocated to a valid verbatim slice.
    - exact_matched is True strictly when original_request_text[start:end] == quote.
    """
    text_len = len(original_request_text)
    notes: List[str] = []
    in_bounds = 0 <= ev.start_char < ev.end_char <= text_len

    # 1. Exact check at supplied offsets.
    if in_bounds and original_request_text[ev.start_char : ev.end_char] == ev.quote:
        computed_line = _line_number_at(original_request_text, ev.start_char)
        if ev.line_number is not None and ev.line_number != computed_line:
            notes.append(f"Line number corrected from {ev.line_number} to {computed_line}.")
        verified_ev = ev.model_copy(update={"line_number": computed_line})

        positions = _find_all_occurrences(original_request_text, ev.quote)
        ambiguous = len(positions) > 1
        if ambiguous:
            notes.append(
                f"Exact quote occurs {len(positions)} times in original request; "
                "source position is ambiguous and requires reviewer confirmation."
            )
        return verified_ev, True, ambiguous, notes

    # 2. Exact substring relocation (only when unambiguous).
    exact_positions = _find_all_occurrences(original_request_text, ev.quote)
    if len(exact_positions) == 1:
        start = exact_positions[0]
        end = start + len(ev.quote)
        line = _line_number_at(original_request_text, start)
        notes.append(
            f"Evidence offsets relocated from [{ev.start_char}:{ev.end_char}] to [{start}:{end}] "
            "to match verbatim source slice."
        )
        return (
            EvidenceQuote(
                quote=original_request_text[start:end],
                start_char=start,
                end_char=end,
                line_number=line,
            ),
            True,
            False,
            notes,
        )

    if len(exact_positions) > 1:
        notes.append(
            f"Quote appears {len(exact_positions)} times in original request and supplied offsets "
            "do not match an exact occurrence; source location is ambiguous."
        )
        if in_bounds:
            return ev.model_copy(update={"line_number": _line_number_at(original_request_text, ev.start_char)}), False, True, notes
        return None, False, True, notes

    # 3. Whitespace-only fallback (never semantic/fuzzy/case/punctuation changes).
    ws_span, ws_ambiguous = _find_unambiguous_whitespace_span(original_request_text, ev.quote)
    if ws_span is not None:
        orig_start, orig_end = ws_span
        orig_slice = original_request_text[orig_start:orig_end]
        line = _line_number_at(original_request_text, orig_start)
        notes.append(
            "Quote matched only after whitespace normalisation; original source slice retained "
            "and marked unverified for exact character match."
        )
        return (
            EvidenceQuote(
                quote=orig_slice,
                start_char=orig_start,
                end_char=orig_end,
                line_number=line,
            ),
            False,
            False,
            notes,
        )

    if ws_ambiguous:
        notes.append(
            "Quote matches multiple whitespace-normalised locations in original request; "
            "rejected as ambiguous."
        )
        if in_bounds:
            return ev.model_copy(update={"line_number": _line_number_at(original_request_text, ev.start_char)}), False, True, notes
        return None, False, True, notes

    # 4. Completely unsupported / altered quote.
    if in_bounds:
        notes.append(
            "Unsupported quote: text does not match verbatim at the supplied offsets "
            "and was not found in original_request_text."
        )
        return ev.model_copy(update={"line_number": _line_number_at(original_request_text, ev.start_char)}), False, False, notes

    notes.append(
        f"Unsupported quote: span [{ev.start_char}:{ev.end_char}] exceeds original request length ({text_len}) "
        "and quote was not found verbatim."
    )
    return None, False, False, notes


def verify_quote_list(
    original_request_text: str,
    quotes: Sequence[EvidenceQuote],
) -> Tuple[List[EvidenceQuote], bool, bool, List[str]]:
    """Verify a list of EvidenceQuote items against original_request_text.

    Returns (valid_quotes, all_exact_matched, any_ambiguous, notes).
    """
    verified: List[EvidenceQuote] = []
    all_exact = len(quotes) > 0
    any_ambiguous = False
    notes: List[str] = []

    for ev in quotes:
        checked_ev, matched, ambiguous, q_notes = _verify_single_quote(original_request_text, ev)
        notes.extend(q_notes)
        if checked_ev is None:
            all_exact = False
        else:
            verified.append(checked_ev)
            if not matched:
                all_exact = False
        if ambiguous:
            any_ambiguous = True

    return verified, all_exact, any_ambiguous, notes


def verify_component_evidence(
    original_request_text: str,
    components: Sequence[ProjectComponent],
) -> List[ProjectComponent]:
    """Verify and repair ProjectComponent evidence spans without inventing quotes."""
    results: List[ProjectComponent] = []
    for comp in components:
        if not comp.evidence:
            results.append(comp)
            continue
        verified_quotes, _, _, _ = verify_quote_list(original_request_text, comp.evidence)
        results.append(comp.model_copy(update={"evidence": verified_quotes}))
    return results


def _convert_unsupported_diagnostic(item: Any) -> UnsupportedCandidateReview:
    """Convert AI engine UnsupportedCandidateDiagnostic (or dict/review) to shared schema."""
    if isinstance(item, UnsupportedCandidateReview):
        return item
    if hasattr(item, "model_dump"):
        return UnsupportedCandidateReview.model_validate(item.model_dump())
    return UnsupportedCandidateReview.model_validate(item)


def verify_evidence(
    original_request_text: str,
    requirements: List[RequirementItem],
) -> List[RequirementItem]:
    """Verify quotation spans and set verification flags without inventing evidence.

    Preserves the shared foundation signature.
    - Guarantees quote_matched_exactly=True ONLY when every quote matches the exact
      slice original_request_text[start_char:end_char].
    - Never sets semantic_verified=True for AI-extracted items.
    - Preserves edit_provenance verbatim (and respects manual_edit semantic flags).
    - Downgrades Confirmed requirements with failed/unmatched evidence to Unclear
      (or Missing if out-of-bounds with zero valid slices) so unsupported claims can
      never enter confirmed_deliverables.
    """
    verified_items, _ = _verify_requirements_internal(
        original_request_text,
        requirements,
        drop_unlocatable_to_diagnostics=False,
        existing_diag_count=0,
    )
    return verified_items


def _verify_requirements_internal(
    original_request_text: str,
    requirements: Sequence[RequirementItem],
    *,
    drop_unlocatable_to_diagnostics: bool,
    existing_diag_count: int,
) -> Tuple[List[RequirementItem], List[UnsupportedCandidateReview]]:
    verified_requirements: List[RequirementItem] = []
    dropped_diagnostics: List[UnsupportedCandidateReview] = []
    diag_seq = existing_diag_count

    for req in requirements:
        is_manual_edit = req.edit_provenance.source == "manual_edit"
        # Exact quote matching is NEVER proof of semantic correctness.
        # Only preserve semantic_verified=True when explicitly set on a manual human edit.
        semantic_verified = bool(req.verification.semantic_verified) if is_manual_edit else False
        flagged_reason = req.verification.flagged_reason
        note = req.verification.note or _DEFAULT_NOTE
        if _DEFAULT_NOTE.lower() not in note.lower():
            note = f"{note.strip()} {_DEFAULT_NOTE}".strip()

        if req.status == "Missing":
            cleaned_evidence: List[EvidenceQuote] = []
            if req.evidence:
                verified_quotes, _, _, q_notes = verify_quote_list(original_request_text, req.evidence)
                cleaned_evidence = verified_quotes
                for msg in q_notes:
                    flagged_reason = _append_reason(flagged_reason, msg)
                flagged_reason = _append_reason(
                    flagged_reason,
                    "Missing requirement carries unexpected evidence quote(s); retained for review.",
                )
            verified_requirements.append(
                req.model_copy(
                    update={
                        "evidence": cleaned_evidence,
                        "verification": VerificationFlags(
                            quote_matched_exactly=False,
                            semantic_verified=semantic_verified,
                            flagged_reason=flagged_reason,
                            note=note,
                        ),
                        "edit_provenance": req.edit_provenance,
                    }
                )
            )
            continue

        # Confirmed or Unclear requirement.
        verified_quotes, all_exact, any_ambiguous, q_notes = verify_quote_list(
            original_request_text,
            req.evidence,
        )
        for msg in q_notes:
            flagged_reason = _append_reason(flagged_reason, msg)

        if not verified_quotes:
            cited = [e.quote for e in req.evidence]
            failure_reason = _append_reason(
                flagged_reason,
                "EvidenceGuard rejected requirement: no valid verbatim quote within request bounds.",
            )
            if drop_unlocatable_to_diagnostics:
                diag_seq += 1
                dropped_diagnostics.append(
                    UnsupportedCandidateReview(
                        id=f"DIAG-{diag_seq:03d}",
                        diagnostic_type="unsupported_quote_candidate",
                        category=req.category,
                        description=req.description,
                        original_status=req.status,
                        cited_quotes=cited,
                        reason=failure_reason,
                    )
                )
                continue

            # Standalone verify_evidence() fallback: keep valid RequirementItem that
            # can NEVER enter confirmed_deliverables.
            verified_requirements.append(
                req.model_copy(
                    update={
                        "status": "Missing",
                        "evidence": [],
                        "verification": VerificationFlags(
                            quote_matched_exactly=False,
                            semantic_verified=False,
                            flagged_reason=failure_reason,
                            note=note,
                        ),
                        "clarification_needed": req.clarification_needed
                        or "Verify supporting statement in the original client request.",
                        "edit_provenance": req.edit_provenance,
                    }
                )
            )
            continue

        new_status = req.status
        clarification_needed = req.clarification_needed
        relevance_issue = _check_evidence_relevance(req, verified_quotes)
        if relevance_issue:
            flagged_reason = _append_reason(flagged_reason, relevance_issue)
            if new_status == "Confirmed":
                new_status = "Unclear"
                clarification_needed = (
                    clarification_needed
                    or "Verify that the cited client wording actually supports this requirement claim."
                )

        if req.status == "Confirmed" and not all_exact:
            new_status = "Unclear"
            flagged_reason = _append_reason(
                flagged_reason,
                "Downgraded from Confirmed to Unclear because supporting quote failed exact verification.",
            )
            clarification_needed = (
                clarification_needed
                or "Confirm the exact client wording supporting this requirement before adding it to confirmed scope."
            )
        elif any_ambiguous and not flagged_reason:
            flagged_reason = (
                "Supporting quote appears multiple times in original request; confirm intended occurrence."
            )

        verified_requirements.append(
            req.model_copy(
                update={
                    "status": new_status,
                    "evidence": verified_quotes,
                    "verification": VerificationFlags(
                        quote_matched_exactly=all_exact,
                        semantic_verified=semantic_verified,
                        flagged_reason=flagged_reason,
                        note=note,
                    ),
                    "clarification_needed": clarification_needed,
                    "edit_provenance": req.edit_provenance,
                }
            )
        )

    return verified_requirements, dropped_diagnostics


def _next_diag_number(existing: Sequence[UnsupportedCandidateReview]) -> int:
    """Return the highest existing numeric DIAG-<n> suffix (0 if none)."""
    max_num = 0
    for item in existing:
        if item.id.startswith("DIAG-") and item.id[5:].isdigit():
            max_num = max(max_num, int(item.id[5:]))
    return max(max_num, len(existing))


def guard_evidence_bundle(
    original_request_text: str,
    requirements: Sequence[RequirementItem],
    *,
    unsupported_candidates: Optional[Sequence[Any]] = None,
    components: Optional[Sequence[ProjectComponent]] = None,
) -> EvidenceGuardResult:
    """Run full EvidenceGuard verification for the analysis pipeline.

    Preserves AI unsupported_candidates diagnostics alongside any additional
    out-of-bounds failures caught during deterministic verification (never
    misclassifying extraction failures as Missing decisions).
    """
    converted_existing = [
        _convert_unsupported_diagnostic(item) for item in (unsupported_candidates or [])
    ]
    verified_reqs, dropped = _verify_requirements_internal(
        original_request_text,
        requirements,
        drop_unlocatable_to_diagnostics=True,
        existing_diag_count=_next_diag_number(converted_existing),
    )
    all_unsupported = converted_existing + dropped
    verified_components = (
        verify_component_evidence(original_request_text, components)
        if components is not None
        else []
    )

    orig_status_by_id = {r.id: r.status for r in requirements}
    downgraded_count = sum(
        1
        for r in verified_reqs
        if orig_status_by_id.get(r.id) == "Confirmed" and r.status != "Confirmed"
    )
    flagged_count = sum(1 for r in verified_reqs if r.verification.flagged_reason)

    return EvidenceGuardResult(
        requirements=verified_reqs,
        unsupported_candidates=all_unsupported,
        components=verified_components,
        flagged_count=flagged_count,
        downgraded_count=downgraded_count,
    )
