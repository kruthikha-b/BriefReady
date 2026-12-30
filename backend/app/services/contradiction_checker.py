"""Contradiction processing service (Owner: Charitha).

Validates AI-surfaced contradiction candidates against exact source quotations
and grounded requirement IDs, runs deterministic cross-requirement conflict
checks (timeline durations/dates, budget caps, explicit include vs. exclude),
and preserves unresolved candidates without inventing requirement links.

Core invariants:
- Explicitly conflicting requirements are reclassified to Unclear (retaining
  both quotations and source locations) so conflicting details never enter the
  confirmed brief or confirmed_deliverables.
- Unresolved contradiction candidates never pad requirement_ids with unrelated
  items; they preserve 0 or 1 genuinely linked requirement IDs for review.
- Manual edit provenance (edit_provenance) is always preserved verbatim.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.schemas import (
    ContradictionItem,
    EvidenceQuote,
    RequirementItem,
    UnresolvedContradictionReview,
)
from app.services.evidence_guard import _append_reason, _verify_single_quote, verify_quote_list

_WORD_NUMBERS: Dict[str, float] = {
    "a": 1.0,
    "an": 1.0,
    "one": 1.0,
    "two": 2.0,
    "three": 3.0,
    "four": 4.0,
    "five": 5.0,
    "six": 6.0,
    "seven": 7.0,
    "eight": 8.0,
    "nine": 9.0,
    "ten": 10.0,
    "eleven": 11.0,
    "twelve": 12.0,
    "thirteen": 13.0,
    "fourteen": 14.0,
    "fifteen": 15.0,
    "sixteen": 16.0,
    "seventeen": 17.0,
    "eighteen": 18.0,
    "nineteen": 19.0,
    "twenty": 20.0,
    "thirty": 30.0,
    "forty": 40.0,
    "fifty": 50.0,
    "sixty": 60.0,
}

_DURATION_UNIT_DAYS: Dict[str, float] = {
    "day": 1.0,
    "days": 1.0,
    "business day": 1.0,
    "business days": 1.0,
    "week": 7.0,
    "weeks": 7.0,
    "month": 30.0,
    "months": 30.0,
    "year": 365.0,
    "years": 365.0,
}

_DURATION_PATTERN = re.compile(
    r"\b(?P<num>\d+(?:\.\d+)?|"
    + "|".join(sorted(_WORD_NUMBERS.keys(), key=len, reverse=True))
    + r")\s+(?P<unit>business\s+days?|days?|weeks?|months?|years?)\b",
    re.IGNORECASE,
)

_PHASE_MARKER_PATTERN = re.compile(r"\b(phase\s*\d+|milestone\s*\d+|sprint\s*\d+|mvp|v\d+)\b", re.IGNORECASE)

_CONDITIONAL_EXTENSION_PATTERN = re.compile(
    r"\b("
    r"though\s+(?:we\s+)?can\s+take|however\s+(?:we\s+)?can\s+take|"
    r"okay\s+if|ok\s+if|if\s+needed|if\s+required|"
    r"if\s+[^.,;]{1,50}\b(?:need|needs|require|requires|take|takes)\b|"
    r"unless\b|depending\s+on|subject\s+to|in\s+case|provided\s+that|"
    r"extra\s+work|extension|contingency|buffer|preferred|ideally|"
    r"flexible\s+(?:up\s+to|if|depending)"
    r")\b",
    re.IGNORECASE,
)

_HARD_COMMITMENT_PATTERN = re.compile(
    r"\b(must\s+be\s+delivered|strict\b|hard\s+(?:budget|cap|deadline|limit)|"
    r"maximum\s+budget|cannot\s+exceed|non-negotiable|no\s+later\s+than)\b",
    re.IGNORECASE,
)

_REVISION_CONFLICT_PATTERN = re.compile(r"\bactually\b", re.IGNORECASE)


def is_conditional_alternative_statement(text: str) -> bool:
    """Return True when text expresses a conditional extension or flexible preference."""
    if not text:
        return False
    if _REVISION_CONFLICT_PATTERN.search(text):
        return False
    return bool(_CONDITIONAL_EXTENSION_PATTERN.search(text))


def is_conditional_alternative_pair(text_a: str, text_b: str) -> bool:
    """Return True when two statements represent a target + conditional extension, not a hard conflict."""
    combined = f"{text_a} {text_b}"
    if _REVISION_CONFLICT_PATTERN.search(combined):
        return False
    # If BOTH sides state hard/mandatory commitments, treat as a genuine contradiction.
    if _HARD_COMMITMENT_PATTERN.search(text_a) and _HARD_COMMITMENT_PATTERN.search(text_b):
        return False
    # If a strict/hard cap directly opposes another statement without a shared conditional clause, keep flagged.
    if _HARD_COMMITMENT_PATTERN.search(text_a) and not _CONDITIONAL_EXTENSION_PATTERN.search(text_a):
        if _HARD_COMMITMENT_PATTERN.search(text_b):
            return False
    return bool(
        _CONDITIONAL_EXTENSION_PATTERN.search(text_a)
        or _CONDITIONAL_EXTENSION_PATTERN.search(text_b)
    )

_MONTH_NAMES = (
    "january|february|march|april|may|june|july|august|september|october|november|december|"
    "jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"
)
_DATE_PATTERN = re.compile(
    rf"\b(?:{_MONTH_NAMES})\.?\s+\d{{1,2}}(?:,\s*\d{{4}})?\b|\b\d{{4}}-\d{{2}}-\d{{2}}\b",
    re.IGNORECASE,
)

_MONEY_PATTERN = re.compile(
    r"(?:(?P<sym>[\$€£₹])\s*(?P<amt1>\d[\d,]*(?:\.\d+)?)\s*(?P<mult1>[kKmM])?)"
    r"|(?:(?P<amt2>\d[\d,]*(?:\.\d+)?)\s*(?P<mult2>[kKmM])?\s*(?P<cur>USD|EUR|GBP|INR)\b)",
    re.IGNORECASE,
)

_MONEY_WORD_PATTERN = re.compile(
    r"\b(?P<word>one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty)\s+thousand\b",
    re.IGNORECASE,
)

_EXCLUSION_KEYWORDS = re.compile(
    r"\b(out of scope|exclude|excluded|not included|not in scope|deferred|not required|without\s+|no\s+(?:support\s+for|need\s+for))\b",
    re.IGNORECASE,
)
_RECURRING_COST_PATTERN = re.compile(
    r"\b(per\s+month|monthly|/\s*mo|per\s+year|annually|yearly|/\s*yr|per\s+hour|hourly|/\s*hr)\b",
    re.IGNORECASE,
)
_CURRENCY_MAP: Dict[str, str] = {
    "$": "USD",
    "usd": "USD",
    "€": "EUR",
    "eur": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "₹": "INR",
    "inr": "INR",
}
_INCLUSION_KEYWORDS = re.compile(
    r"\b(must support|must include|include|required|need|needs|support|build|with)\b",
    re.IGNORECASE,
)
_SCOPE_TOPICS = (
    "ios",
    "android",
    "offline mode",
    "push notifications",
    "native mobile app",
    "mobile app",
    "seo",
    "paid ads",
    "blog",
    "wishlist",
    "multi-currency",
    "stripe checkout",
    "paypal",
    "sso",
    "pdf export",
    "csv export",
)


@dataclass
class ContradictionProcessingResult:
    """Output of contradiction validation and deterministic conflict checks."""

    requirements: List[RequirementItem] = field(default_factory=list)
    contradictions: List[ContradictionItem] = field(default_factory=list)
    unresolved_contradictions: List[UnresolvedContradictionReview] = field(default_factory=list)
    reclassified_requirement_ids: List[str] = field(default_factory=list)


def _spans_overlap(a: EvidenceQuote, b: EvidenceQuote) -> bool:
    return a.start_char < b.end_char and b.start_char < a.end_char


def _merge_unique_evidence(quotes: Sequence[EvidenceQuote]) -> List[EvidenceQuote]:
    result: List[EvidenceQuote] = []
    seen: Set[Tuple[int, int, str]] = set()
    for ev in quotes:
        key = (ev.start_char, ev.end_char, ev.quote)
        if key not in seen:
            seen.add(key)
            result.append(ev)
    return result


def _extract_durations(text: str) -> List[Tuple[float, str]]:
    """Extract (days, raw_phrase) durations from text."""
    results: List[Tuple[float, str]] = []
    for match in _DURATION_PATTERN.finditer(text):
        raw_num = match.group("num").lower()
        unit = re.sub(r"\s+", " ", match.group("unit").lower())
        num = _WORD_NUMBERS.get(raw_num)
        if num is None:
            try:
                num = float(raw_num)
            except ValueError:
                continue
        factor = _DURATION_UNIT_DAYS.get(unit)
        if factor is None:
            continue
        results.append((round(num * factor, 2), match.group(0)))
    return results


def _extract_dates(text: str) -> List[str]:
    return [re.sub(r"\s+", " ", m.group(0).strip().rstrip(".")).lower() for m in _DATE_PATTERN.finditer(text)]


def _extract_money_values(text: str) -> List[Tuple[float, Optional[str], str]]:
    """Extract monetary values normalized to (magnitude, currency_or_none, raw_phrase)."""
    results: List[Tuple[float, Optional[str], str]] = []
    for match in _MONEY_PATTERN.finditer(text):
        amt_str = (match.group("amt1") or match.group("amt2") or "").replace(",", "")
        mult = (match.group("mult1") or match.group("mult2") or "").lower()
        raw_cur = (match.group("sym") or match.group("cur") or "").lower()
        currency = _CURRENCY_MAP.get(raw_cur)
        if not amt_str:
            continue
        try:
            value = float(amt_str)
        except ValueError:
            continue
        if mult == "k":
            value *= 1000.0
        elif mult == "m":
            value *= 1_000_000.0
        results.append((round(value, 2), currency, match.group(0).strip()))

    if not results:
        for match in _MONEY_WORD_PATTERN.finditer(text):
            word = match.group("word").lower()
            if word in _WORD_NUMBERS:
                results.append((round(_WORD_NUMBERS[word] * 1000.0, 2), None, match.group(0).strip()))
    return results


def _extract_phase_markers(text: str) -> Set[str]:
    return {re.sub(r"\s+", "", m.group(0).lower()) for m in _PHASE_MARKER_PATTERN.finditer(text)}


def _extract_topics(text: str) -> Set[str]:
    lowered = text.lower()
    matched: Set[str] = set()
    for topic in _SCOPE_TOPICS:
        if topic == "mobile app":
            # Do not match "mobile app" inside "native mobile app" to avoid false conflicts.
            if re.search(r"(?<!native\s)\bmobile app\b", lowered):
                matched.add(topic)
        elif re.search(rf"\b{re.escape(topic)}\b", lowered):
            matched.add(topic)
    return matched


def _req_source_text(req: RequirementItem) -> str:
    if req.evidence:
        return " ".join(ev.quote for ev in req.evidence)
    return req.description


def _convert_unresolved(item: Any) -> UnresolvedContradictionReview:
    if isinstance(item, UnresolvedContradictionReview):
        return item
    if hasattr(item, "model_dump"):
        return UnresolvedContradictionReview.model_validate(item.model_dump())
    return UnresolvedContradictionReview.model_validate(item)


def _pair_key(req_ids: Sequence[str]) -> Tuple[str, ...]:
    return tuple(sorted(set(req_ids)))


def _detect_deterministic_conflicts(
    original_request_text: str,
    requirements: Sequence[RequirementItem],
    existing_pairs: Set[Tuple[str, ...]],
) -> List[ContradictionItem]:
    """Detect high-precision numeric/date/include-exclude conflicts across grounded requirements."""
    grounded = [r for r in requirements if r.status != "Missing" and r.evidence]
    found: List[ContradictionItem] = []

    def _add_conflict(
        req_a: RequirementItem,
        req_b: RequirementItem,
        description: str,
        severity: str,
    ) -> None:
        key = _pair_key([req_a.id, req_b.id])
        if key in existing_pairs:
            return
        combined_evidence = _merge_unique_evidence(list(req_a.evidence) + list(req_b.evidence))
        verified_ev, all_exact, _, _ = verify_quote_list(original_request_text, combined_evidence)
        if len(verified_ev) < 2:
            return
        existing_pairs.add(key)
        found.append(
            ContradictionItem(
                id="CON-TEMP",
                requirement_ids=[req_a.id, req_b.id],
                description=description,
                severity=severity,  # type: ignore[arg-type]
                evidence=verified_ev,
                verified=bool(all_exact and len(verified_ev) >= 2),
                resolution_status="Needs Client Review",
            )
        )

    # 1. Timeline duration and calendar-date conflicts.
    timeline_reqs = [r for r in grounded if r.category == "timeline"]
    for i in range(len(timeline_reqs)):
        for j in range(i + 1, len(timeline_reqs)):
            ra, rb = timeline_reqs[i], timeline_reqs[j]
            ta, tb = _req_source_text(ra), _req_source_text(rb)
            phases_a, phases_b = _extract_phase_markers(ta), _extract_phase_markers(tb)
            if phases_a and phases_b and phases_a != phases_b:
                continue
            if is_conditional_alternative_pair(ta, tb):
                continue

            dur_a, dur_b = _extract_durations(ta), _extract_durations(tb)
            if dur_a and dur_b:
                days_a = {d[0] for d in dur_a}
                days_b = {d[0] for d in dur_b}
                if len(days_a) == 1 and len(days_b) == 1 and days_a != days_b:
                    _add_conflict(
                        ra,
                        rb,
                        f"Conflicting delivery timelines stated: '{dur_a[0][1]}' ({ra.id}) vs. '{dur_b[0][1]}' ({rb.id}).",
                        "Critical",
                    )
                    continue

            dates_a, dates_b = set(_extract_dates(ta)), set(_extract_dates(tb))
            if dates_a and dates_b and dates_a != dates_b:
                _add_conflict(
                    ra,
                    rb,
                    f"Conflicting deadline dates stated: '{next(iter(dates_a))}' ({ra.id}) vs. '{next(iter(dates_b))}' ({rb.id}).",
                    "Critical",
                )

    # 2. Budget cap conflicts.
    budget_reqs = [r for r in grounded if r.category == "budget"]
    for i in range(len(budget_reqs)):
        for j in range(i + 1, len(budget_reqs)):
            ra, rb = budget_reqs[i], budget_reqs[j]
            ta, tb = _req_source_text(ra), _req_source_text(rb)
            phases_a, phases_b = _extract_phase_markers(ta), _extract_phase_markers(tb)
            if phases_a and phases_b and phases_a != phases_b:
                continue
            # Avoid comparing recurring operational costs (e.g., $500/mo) with one-time build budgets.
            if bool(_RECURRING_COST_PATTERN.search(ta)) != bool(_RECURRING_COST_PATTERN.search(tb)):
                continue
            if is_conditional_alternative_pair(ta, tb) and not (
                _HARD_COMMITMENT_PATTERN.search(ta) or _HARD_COMMITMENT_PATTERN.search(tb)
            ):
                continue
            money_a, money_b = _extract_money_values(ta), _extract_money_values(tb)
            if money_a and money_b:
                vals_a = {m[0] for m in money_a}
                vals_b = {m[0] for m in money_b}
                cur_a = {m[1] for m in money_a if m[1] is not None}
                cur_b = {m[1] for m in money_b if m[1] is not None}
                # Do not treat different explicit currencies (e.g., USD vs EUR) as equal-unit conflicts.
                if cur_a and cur_b and cur_a != cur_b:
                    continue
                if len(vals_a) == 1 and len(vals_b) == 1 and vals_a != vals_b:
                    _add_conflict(
                        ra,
                        rb,
                        f"Conflicting budget figures stated: '{money_a[0][2]}' ({ra.id}) vs. '{money_b[0][2]}' ({rb.id}).",
                        "Critical",
                    )

    # 3. Explicit inclusion vs. exclusion conflicts.
    exclusion_reqs = [r for r in grounded if r.category == "exclusions" or _EXCLUSION_KEYWORDS.search(_req_source_text(r))]
    inclusion_reqs = [r for r in grounded if r.category != "exclusions" and not _EXCLUSION_KEYWORDS.search(_req_source_text(r))]
    for inc in inclusion_reqs:
        inc_text = _req_source_text(inc)
        if not _INCLUSION_KEYWORDS.search(inc_text):
            continue
        inc_topics = _extract_topics(inc_text)
        if not inc_topics:
            continue
        for exc in exclusion_reqs:
            if inc.id == exc.id:
                continue
            exc_text = _req_source_text(exc)
            if not _EXCLUSION_KEYWORDS.search(exc_text):
                continue
            overlap = inc_topics & _extract_topics(exc_text)
            if overlap:
                topic_list = ", ".join(sorted(overlap))
                _add_conflict(
                    inc,
                    exc,
                    f"Scope conflict on '{topic_list}': {inc.id} includes it while {exc.id} excludes or defers it.",
                    "High",
                )

    return found


def process_contradictions(
    original_request_text: str,
    requirements: List[RequirementItem],
    *,
    candidate_contradictions: Optional[Sequence[ContradictionItem]] = None,
    unresolved_candidates: Optional[Sequence[Any]] = None,
) -> ContradictionProcessingResult:
    """Validate candidate contradictions, detect deterministic conflicts, and downgrade conflicting items."""
    req_by_id: Dict[str, RequirementItem] = {r.id: r for r in requirements}
    grounded_ids: Set[str] = {r.id for r in requirements if r.status != "Missing" and r.evidence}

    validated: List[ContradictionItem] = []
    unresolved: List[UnresolvedContradictionReview] = []
    seen_pairs: Set[Tuple[str, ...]] = set()
    conflict_notes: Dict[str, List[str]] = {}
    conditional_notes: Dict[str, List[str]] = {}
    reclassify_ids: Set[str] = set()
    conditional_reclassify_ids: Set[str] = set()

    # 1. Validate AI-surfaced candidate contradictions.
    for cand in candidate_contradictions or []:
        verified_ev: List[EvidenceQuote] = []
        unmatched_quotes: List[str] = []
        all_exact = len(cand.evidence) > 0
        for ev in cand.evidence:
            checked_ev, matched, _, _ = _verify_single_quote(original_request_text, ev)
            if checked_ev is None:
                all_exact = False
                unmatched_quotes.append(ev.quote)
            else:
                verified_ev.append(checked_ev)
                if not matched:
                    all_exact = False
                    if original_request_text[checked_ev.start_char : checked_ev.end_char] != ev.quote:
                        unmatched_quotes.append(ev.quote)

        # Keep only distinct, existing, grounded requirement IDs whose evidence spans
        # genuinely overlap the verified conflict evidence (never attach unrelated IDs).
        valid_req_ids: List[str] = []
        for rid in cand.requirement_ids:
            if rid not in grounded_ids or rid in valid_req_ids:
                continue
            req = req_by_id[rid]
            if verified_ev and any(
                _spans_overlap(con_ev, req_ev) for con_ev in verified_ev for req_ev in req.evidence
            ):
                valid_req_ids.append(rid)

        if len(valid_req_ids) >= 2 and verified_ev:
            ev_text = " ".join(e.quote for e in verified_ev)
            linked_cats = {req_by_id[rid].category for rid in valid_req_ids}
            is_cond_timeline_or_budget = (
                bool(linked_cats & {"timeline", "budget"})
                and is_conditional_alternative_statement(ev_text)
                and not _HARD_COMMITMENT_PATTERN.search(ev_text)
            )
            if is_cond_timeline_or_budget and cand.resolution_status != "Resolved":
                unres_id = f"CON-U{len(unresolved) + 1:03d}"
                unresolved.append(
                    UnresolvedContradictionReview(
                        id=unres_id,
                        description=cand.description,
                        severity="Medium",
                        requirement_categories=sorted(linked_cats),
                        linked_requirement_ids=valid_req_ids[:1],
                        evidence=verified_ev,
                        unmatched_quotes=unmatched_quotes,
                        verified=False,
                        resolution_status="Unresolved Candidate",
                        reason=(
                            "Conditional alternative / flexible preference (not a hard contradiction): "
                            "statements express a preferred target with a conditional extension; "
                            "both statements are preserved and require clarification on extension conditions."
                        ),
                    )
                )
                for rid in valid_req_ids:
                    conditional_notes.setdefault(rid, []).append(unres_id)
                    conditional_reclassify_ids.add(rid)
                continue

            is_verified = bool(all_exact and len(verified_ev) >= 2)
            con_id = f"CON-{len(validated) + 1:03d}"
            item = ContradictionItem(
                id=con_id,
                requirement_ids=valid_req_ids,
                description=cand.description,
                severity=cand.severity,
                evidence=verified_ev,
                verified=is_verified,
                resolution_status=cand.resolution_status if cand.resolution_status == "Resolved" else "Needs Client Review",
            )
            validated.append(item)
            seen_pairs.add(_pair_key(valid_req_ids))
            if item.resolution_status != "Resolved":
                for rid in valid_req_ids:
                    conflict_notes.setdefault(rid, []).append(con_id)
                    reclassify_ids.add(rid)
        else:
            # Downgrade cleanly to UnresolvedContradictionReview without padding unrelated IDs.
            unres_id = f"CON-U{len(unresolved) + 1:03d}"
            kept_ids = valid_req_ids[:1]
            reason = (
                "Candidate contradiction could not be validated against >=2 distinct grounded requirements "
                "with verbatim overlapping source evidence; preserved without inventing requirement links."
            )
            unresolved.append(
                UnresolvedContradictionReview(
                    id=unres_id,
                    description=cand.description,
                    severity=cand.severity,
                    requirement_categories=[req_by_id[rid].category for rid in kept_ids if rid in req_by_id],
                    linked_requirement_ids=kept_ids,
                    evidence=verified_ev,
                    unmatched_quotes=unmatched_quotes,
                    verified=False,
                    resolution_status="Unresolved Candidate",
                    reason=reason,
                )
            )
            for rid in kept_ids:
                conflict_notes.setdefault(rid, []).append(unres_id)

    # 2. Preserve and verify AI-surfaced unresolved contradiction candidates.
    for raw_unres in unresolved_candidates or []:
        cand_unres = _convert_unresolved(raw_unres)
        verified_ev, _, _, _ = verify_quote_list(original_request_text, cand_unres.evidence)
        kept_ids: List[str] = []
        for rid in cand_unres.linked_requirement_ids:
            if rid in grounded_ids and rid not in kept_ids:
                kept_ids.append(rid)

        unres_id = f"CON-U{len(unresolved) + 1:03d}"
        # Keep unresolved candidate strictly at 0 or 1 linked requirement IDs (no invented links).
        if len(kept_ids) > 1:
            kept_ids = kept_ids[:1]

        unresolved.append(
            UnresolvedContradictionReview(
                id=unres_id,
                description=cand_unres.description,
                severity=cand_unres.severity,
                requirement_categories=cand_unres.requirement_categories,
                linked_requirement_ids=kept_ids,
                evidence=verified_ev,
                unmatched_quotes=cand_unres.unmatched_quotes,
                verified=False,
                resolution_status="Unresolved Candidate",
                reason=cand_unres.reason,
            )
        )
        for rid in kept_ids:
            conflict_notes.setdefault(rid, []).append(unres_id)
            if cand_unres.severity in ("Critical", "High"):
                reclassify_ids.add(rid)

    # 3. Deterministic cross-requirement conflict detection (catches missed conflicts).
    det_conflicts = _detect_deterministic_conflicts(original_request_text, requirements, seen_pairs)
    for det in det_conflicts:
        con_id = f"CON-{len(validated) + 1:03d}"
        item = det.model_copy(update={"id": con_id})
        validated.append(item)
        for rid in item.requirement_ids:
            conflict_notes.setdefault(rid, []).append(con_id)
            reclassify_ids.add(rid)

    # 4. Reclassify conflicting Confirmed requirements to Unclear while preserving quotes & provenance.
    updated_requirements: List[RequirementItem] = []
    reclassified: List[str] = []

    for req in requirements:
        con_ids = conflict_notes.get(req.id, [])
        cond_ids = conditional_notes.get(req.id, [])
        is_conflict_reclassify = req.id in reclassify_ids and req.status == "Confirmed"
        is_cond_reclassify = req.id in conditional_reclassify_ids and req.status == "Confirmed"
        should_reclassify = is_conflict_reclassify or is_cond_reclassify

        # Also annotate grounded conditional-alternative timeline/budget statements clearly without
        # stamping misleading conflict wording.
        if not con_ids and not cond_ids and not should_reclassify:
            if (
                req.category in ("timeline", "budget")
                and req.status != "Missing"
                and req.evidence
                and is_conditional_alternative_statement(_req_source_text(req))
            ):
                flagged_reason = _append_reason(
                    req.verification.flagged_reason,
                    "Conditional alternative / flexible preference noted (not a hard contradiction); "
                    "confirm primary target and extension conditions.",
                )
                clarification = req.clarification_needed or (
                    f"Confirm the primary {req.category} target and exact conditions under which the extension applies."
                )
                new_status = "Unclear" if req.status == "Confirmed" else req.status
                if new_status != req.status:
                    reclassified.append(req.id)
                updated_requirements.append(
                    req.model_copy(
                        update={
                            "status": new_status,
                            "verification": req.verification.model_copy(
                                update={"flagged_reason": flagged_reason}
                            ),
                            "clarification_needed": clarification,
                            "edit_provenance": req.edit_provenance,
                        }
                    )
                )
                continue
            updated_requirements.append(req)
            continue

        flagged_reason = req.verification.flagged_reason
        if con_ids:
            unique_ids = list(dict.fromkeys(con_ids))
            flagged_reason = _append_reason(
                flagged_reason,
                f"Conflict detected requiring client clarification ({', '.join(unique_ids)}).",
            )
        if cond_ids and not con_ids:
            unique_cond = list(dict.fromkeys(cond_ids))
            flagged_reason = _append_reason(
                flagged_reason,
                f"Conditional alternative / flexible preference noted ({', '.join(unique_cond)}); "
                "confirm primary target and extension trigger conditions.",
            )

        new_status = "Unclear" if should_reclassify else req.status
        clarification = req.clarification_needed
        if is_conflict_reclassify:
            reclassified.append(req.id)
            flagged_reason = _append_reason(
                flagged_reason,
                "Reclassified from Confirmed to Unclear due to conflicting statements; "
                "final decision must be 'To be confirmed' until resolved.",
            )
            clarification = (
                clarification
                or f"Resolve conflicting statements for {req.category.replace('_', ' ')} before confirming scope."
            )
        elif is_cond_reclassify:
            reclassified.append(req.id)
            clarification = (
                clarification
                or f"Confirm the preferred {req.category.replace('_', ' ')} target and exact conditions for the extension."
            )
        elif cond_ids and not con_ids and not clarification:
            clarification = (
                f"Confirm the preferred {req.category.replace('_', ' ')} target and exact conditions for the extension."
            )

        updated_requirements.append(
            req.model_copy(
                update={
                    "status": new_status,
                    "verification": req.verification.model_copy(
                        update={"flagged_reason": flagged_reason}
                    ),
                    "clarification_needed": clarification,
                    "edit_provenance": req.edit_provenance,
                }
            )
        )

    return ContradictionProcessingResult(
        requirements=updated_requirements,
        contradictions=validated,
        unresolved_contradictions=unresolved,
        reclassified_requirement_ids=reclassified,
    )


def detect_contradictions(
    original_request_text: str,
    requirements: List[RequirementItem],
    *,
    candidate_contradictions: Optional[Sequence[ContradictionItem]] = None,
    unresolved_candidates: Optional[Sequence[Any]] = None,
) -> List[ContradictionItem]:
    """Identify and verify conflicting statements across extracted requirements.

    Preserves the shared foundation signature while accepting optional AI candidate
    contradictions and unresolved candidates via keyword arguments.
    For updated requirements and unresolved candidates, call process_contradictions().
    """
    result = process_contradictions(
        original_request_text,
        requirements,
        candidate_contradictions=candidate_contradictions,
        unresolved_candidates=unresolved_candidates,
    )
    return result.contradictions
