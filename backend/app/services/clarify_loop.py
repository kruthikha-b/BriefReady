"""ClarifyLoop — deterministic, evidence-safe clarification question generator.

Owner: Sulakshana.

Generates specific, actionable, non-technical follow-up questions from:
- Contradictions (and optional unresolved contradiction candidates)
- Critical blockers
- Unsupported / unverified extraction diagnostics (optional)
- Unclear requirements and Missing project-specific decisions

Never invents project facts or assumes unrequested features. Preserves the
shared 3-argument interface:
    generate_questions(requirements, contradictions, critical_blockers)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.schemas import (
    ClarificationQuestion,
    ContradictionItem,
    CriticalBlocker,
    QuestionPriority,
    RequirementItem,
    SeverityLevel,
)

DEFAULT_MAX_QUESTIONS = 8

_PRIORITY_RANK: Dict[QuestionPriority, int] = {
    "Critical": 0,
    "High": 1,
    "Medium": 2,
    "Low": 3,
}

# Lower value = higher business impact (used as deterministic secondary sort key).
_CATEGORY_IMPACT_RANK: Dict[str, int] = {
    "timeline": 0,
    "scope": 1,
    "budget": 2,
    "acceptance_criteria": 3,
    "written_scope_confirmation": 4,
    "payment_tax_checkout": 5,
    "responsibilities": 6,
    "approval_workflow": 6,
    "dependencies": 7,
    "content_assets": 8,
    "hosting_deployment": 8,
    "exclusions": 9,
    "revision_limits": 10,
    "constraints": 11,
    "features": 12,
    "objectives": 13,
    # Project-specific dimensions
    "catalog_inventory": 14,
    "shipping_fulfillment": 14,
    "legal_compliance": 11,
    "seo_accessibility": 12,
    "responsive_browsers": 14,
    "target_platforms_os": 5,
    "offline_push_capabilities": 12,
    "app_store_submission": 8,
    "device_permissions": 12,
    "architecture_integrations": 7,
    "auth_security": 6,
    "data_model_migration": 8,
    "deployment_environments": 9,
    "data_sources_pipelines": 7,
    "metrics_kpis": 6,
    "role_based_access": 7,
    "export_reporting": 14,
    "design_deliverables_handoff": 12,
    "user_research_testing": 14,
    "brand_guidelines": 13,
    "prototype_interactivity": 14,
    "deliverable_format": 12,
    "target_users_context": 13,
}

# Default client-friendly impact explanations by category.
_CATEGORY_IMPACT_TEXT: Dict[str, str] = {
    "timeline": "delivery schedule and milestone planning",
    "scope": "agreed scope boundaries and preventing unplanned additions",
    "budget": "cost boundaries and commercial terms",
    "acceptance_criteria": "how completed work will be checked and signed off",
    "responsibilities": "who owns each task on the client and delivery sides",
    "dependencies": "external inputs, assets, or access that can delay delivery",
    "exclusions": "items that are explicitly out of scope",
    "revision_limits": "included feedback rounds and change-request handling",
    "written_scope_confirmation": "who gives final written sign-off before kickoff",
    "constraints": "quality, performance, or technical limits",
    "features": "exact features expected in the initial release",
    "objectives": "the main business outcome the project should achieve",
}

# Plain-language fallback questions for missing decisions (common + project-specific).
# Phrased neutrally so they never assume unrequested features or invent facts.
_MISSING_QUESTION_TEMPLATES: Dict[str, str] = {
    "objectives": "What is the main outcome you want this project to achieve for your customers or team?",
    "scope": "Which specific pages or features must be included in this first release, and which can wait for later?",
    "features": "Which specific features are essential for the initial launch?",
    "constraints": "Are there any key quality, speed, device, or technical requirements we need to meet?",
    "budget": "What is the firm maximum budget, currency, and are third-party costs (like hosting or payment fees) separate?",
    "timeline": "What is your firm target launch date, and are there any flexible milestones or hard external events?",
    "responsibilities": "Which tasks will your team handle (such as content, accounts, or testing), and which should the developer handle?",
    "dependencies": "What files, account access, or third-party approvals will your team need to provide, and by when?",
    "acceptance_criteria": "Who will approve the completed project, and what conditions must be met before final delivery?",
    "exclusions": "Are there any related tasks or features that should be clearly marked as out of scope for this project?",
    "revision_limits": "How many rounds of feedback and revisions should be included before additional changes are quoted separately?",
    "written_scope_confirmation": "Who will give final written approval of the scope before work begins?",
    # Website Development
    "content_assets": "Who will provide the text copy, photos, logos, and other media, and when will they be ready?",
    "seo_accessibility": "Are search-engine basics or accessibility standards needed in this release, and if so, which specific items?",
    "hosting_deployment": "Who owns the domain and hosting setup, and who will handle final launch deployment?",
    "responsive_browsers": "Which devices (desktop, tablet, mobile) and web browsers must be supported at launch?",
    # E-Commerce
    "payment_tax_checkout": "Stripe or payment checkout is mentioned — which currencies, tax rules, receipts, and refund expectations apply?",
    "catalog_inventory": "Roughly how many products and variations are included, and where does the initial product/stock data come from?",
    "shipping_fulfillment": "Should customers receive products through shipping, local pickup, or both?",
    "legal_compliance": "Which policy pages or regional privacy/payment rules need to be in place before launch (and who will supply the wording)?",
    # Mobile Application
    "target_platforms_os": "Which platforms are required at launch (for example iOS, Android, or both) and any minimum device versions?",
    "offline_push_capabilities": "Does the app need offline access or notifications, or is online-only use sufficient for launch?",
    "app_store_submission": "Who owns the app store developer accounts and who will manage review submissions and store listings?",
    "device_permissions": "Does the app need access to phone features such as camera, location, or sign-in biometrics?",
    # Software Development
    "architecture_integrations": "Which existing tools, services, or external accounts must this project connect to?",
    "auth_security": "How should users sign in, what user roles are needed, and are there specific security rules to follow?",
    "data_model_migration": "Is there existing data that needs to be moved over, and what backup or retention rules apply?",
    "deployment_environments": "Where should the system be hosted, and who will manage testing environments and ongoing support after launch?",
    # Dashboard & Analytics
    "data_sources_pipelines": "Where does the reporting data come from, and how often should the dashboard update?",
    "metrics_kpis": "Which exact numbers, date filters, and calculations should the dashboard display?",
    "role_based_access": "Who should be able to view, edit, or manage information inside the dashboard?",
    "export_reporting": "Do users need to download or share reports, and if so, in what format?",
    # UI/UX Design
    "design_deliverables_handoff": "Which final design files and number of screens do you expect to receive at handover?",
    "user_research_testing": "Should user interviews or usability testing be included, or are you providing existing findings?",
    "brand_guidelines": "Do you have existing brand colors, fonts, logos, or example references we should follow?",
    "prototype_interactivity": "Do you need clickable mockups or static screens for review, and for which screen sizes?",
    # General fallback
    "deliverable_format": "In what format should the final deliverables be handed over, and what documentation do you need?",
    "target_users_context": "Who are the main users of this project, and where or how will they use it?",
    "approval_workflow": "Who needs to review each milestone, and what is the expected turnaround time for feedback?",
}

_STOPWORDS: Set[str] = {
    "a", "an", "and", "are", "as", "at", "be", "before", "by", "can", "could",
    "do", "does", "for", "from", "have", "how", "if", "in", "included", "into",
    "is", "it", "need", "needed", "needs", "of", "on", "or", "our", "should",
    "so", "specific", "that", "the", "their", "them", "there", "these", "this",
    "to", "we", "what", "when", "where", "which", "who", "will", "with", "would",
    "you", "your", "please", "confirm", "clarify", "agree", "define", "specify",
}

_JARGON_REPLACEMENTS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bCore Web Vitals\b", re.IGNORECASE), "page loading speed targets"),
    (re.compile(r"\bSLA\b"), "support response time"),
    (re.compile(r"\bWCAG\b", re.IGNORECASE), "accessibility standard"),
    (re.compile(r"\bDNS\b"), "domain settings"),
    (re.compile(r"\bRBAC\b", re.IGNORECASE), "user access roles"),
    (re.compile(r"\bCI/CD\b", re.IGNORECASE), "automated release setup"),
    (re.compile(r"\bMVP\b"), "first release"),
    (re.compile(r"\bKPIs?\b"), "key numbers"),
    (re.compile(r"\bUAT\b"), "final review testing"),
    (re.compile(r"\bQA\b"), "testing"),
)

# Categories where blockers are critical by default.
_CRITICAL_BLOCKER_CATEGORIES: Set[str] = {
    "timeline",
    "scope",
    "budget",
    "written_scope_confirmation",
    "acceptance_criteria",
    "payment_tax_checkout",
}


@dataclass
class _CandidateQuestion:
    priority: QuestionPriority
    category: str
    question: str
    reason_parts: List[str] = field(default_factory=list)
    requirement_ids: Set[str] = field(default_factory=set)
    source_rank: int = 3  # 0=contradiction, 1=blocker, 2=unsupported, 3=unclear, 4=missing
    tokens: Set[str] = field(default_factory=set)
    is_protected: bool = False  # True for critical contradictions/blockers


def _normalize_category(category: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", (category or "scope").strip().lower()).strip("_") or "scope"


def _humanize_category(category: str) -> str:
    return _normalize_category(category).replace("_", " ")


def _plain_language(text: str) -> str:
    cleaned = " ".join((text or "").strip().split())
    for pattern, replacement in _JARGON_REPLACEMENTS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def _tokenize(text: str) -> Set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    if union == 0:
        return 0.0
    return len(a & b) / union


def _ensure_question_mark(text: str) -> str:
    cleaned = text.strip().rstrip(".!;:")
    if not cleaned:
        return ""
    if not cleaned.endswith("?"):
        cleaned = f"{cleaned}?"
    return cleaned[0].upper() + cleaned[1:]


def _build_contextual_question(
    req: RequirementItem,
    cat: str,
    all_requirements: Sequence[RequirementItem],
) -> Optional[str]:
    """Generate natural, project-specific questions for common real-world patterns."""
    quote_text = " ".join(ev.quote for ev in req.evidence)
    combined = f"{req.description} {quote_text}".lower()
    all_text = " ".join(
        f"{r.description} {' '.join(ev.quote for ev in r.evidence)}"
        for r in all_requirements
        if r.status != "Missing"
    ).lower()

    # Conditional timeline extension question (e.g. 3 weeks vs 8 weeks if checkout needs extra work)
    if cat == "timeline":
        dur_matches = re.findall(
            r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*(days?|weeks?|months?)\b",
            combined,
            re.IGNORECASE,
        )
        unique_durs = []
        for num, unit in dur_matches:
            token = f"{num.lower()} {unit.lower()}"
            if token not in unique_durs:
                unique_durs.append(token)
        if len(unique_durs) >= 2 and any(
            k in combined for k in ("if ", "though ", "depending", "extra work", "extension", "flexible", "okay if")
        ):
            topic = "checkout" if "checkout" in combined else "the project"
            if topic == "checkout":
                return _ensure_question_mark(
                    f"What checkout requirements would justify extending the timeline from {unique_durs[0]} to {unique_durs[1]}"
                )
            return _ensure_question_mark(
                f"What conditions would justify extending the timeline from {unique_durs[0]} to {unique_durs[1]}"
            )

    # Role-based access tailored to inventory/sales dashboards
    if cat == "role_based_access" and ("stock" in all_text or "inventory" in all_text or "sales" in all_text):
        return "Who should be allowed to update inventory and view sales information?"

    # Physical fulfilment question tailored to delivery/pickup
    if cat == "shipping_fulfillment":
        return "Should customers receive products through shipping, local pickup, or both?"

    # Metrics tailored to dashboards mentioning sales or revenue
    if cat == "metrics_kpis":
        if "sales" in all_text:
            return "Besides monthly sales totals, which other sales figures or date filters should appear on the dashboard?"
        if "revenue" in all_text or "churn" in all_text:
            return "How should each metric (such as churn rate or revenue) be calculated, and over what date range?"
        return "Which key numbers and date filters should appear on the dashboard?"

    # Payment follow-up when a gateway is already stated
    if cat == "payment_tax_checkout" and any(p in all_text for p in ("stripe", "paypal", "checkout")):
        provider = "Stripe" if "stripe" in all_text else "PayPal" if "paypal" in all_text else "your payment provider"
        return f"For {provider} checkout, which currencies, tax rules, receipts, and refund options should be supported?"

    # Approval / acceptance tailored to website/app/storefront
    if cat == "acceptance_criteria":
        noun = (
            "storefront" if "storefront" in all_text
            else "website" if "website" in all_text
            else "dashboard" if "dashboard" in all_text
            else "app" if "app" in all_text
            else "project"
        )
        return f"Who will approve the completed {noun}, and what conditions must be met before final delivery?"

    # Approximate / flexible budget follow-up preserving the stated estimate
    if cat == "budget" and any(k in combined for k in ("roughly", "approx", "around", "flexible", "estimate")):
        money = re.search(r"([\$€£₹]\s*\d[\d,]*(?:\.\d+)?[kKmM]?)", f"{quote_text} {req.description}")
        if money:
            return f"Your estimate is roughly {money.group(1)}—what is the firm maximum budget, currency, and are third-party fees separate?"

    return None


def _clarification_to_question(raw_note: str, category: str) -> str:
    """Convert an imperative clarification_needed note into a polite client question."""
    cleaned = _plain_language(raw_note)
    if not cleaned:
        return _MISSING_QUESTION_TEMPLATES.get(
            category,
            f"Could you clarify the expected details for {_humanize_category(category)}?",
        )

    lowered_clean = cleaned.lower()
    # Replace generic awkward templates with natural project-specific phrasing.
    if (
        lowered_clean.startswith("clarify client expectations for")
        or lowered_clean.startswith("confirm any remaining unspecified details for")
        or lowered_clean.startswith("please clarify client expectations for")
    ):
        return _MISSING_QUESTION_TEMPLATES.get(
            category,
            f"What details should we confirm for {_humanize_category(category)}?",
        )

    if cleaned.endswith("?"):
        # Guard against awkward double phrases like "Which specific details apply for which exact..."
        if "apply for which" in lowered_clean:
            return _MISSING_QUESTION_TEMPLATES.get(category, cleaned)
        return cleaned[0].upper() + cleaned[1:]

    stripped = cleaned.rstrip(".")
    lowered = stripped.lower()

    # Common imperative prefixes -> direct client-friendly questions
    prefixes: Tuple[Tuple[str, str], ...] = (
        ("confirm ", "Can you confirm "),
        ("clarify ", "Can you clarify "),
        ("specify ", "What "),
        ("define ", "How should we define "),
        ("agree on ", "What should we agree on for "),
        ("agree who ", "Who "),
        ("agree ", "Can we confirm "),
        ("identify ", "Who or what should we identify for "),
        ("obtain ", "Who will provide "),
        ("set ", "What should we set for "),
        ("provide ", "Can you share "),
        ("decide ", "What is your decision on "),
        ("choose ", "Which option would you prefer for "),
        ("resolve ", "How should we resolve "),
    )
    for prefix, replacement in prefixes:
        if lowered.startswith(prefix):
            rest = stripped[len(prefix) :].strip()
            if rest.lower().startswith("the "):
                rest = rest[0].lower() + rest[1:]
            if prefix == "specify " and rest.lower().startswith(("which ", "what ", "who ", "how ")):
                return _ensure_question_mark(rest)
            if prefix == "obtain ":
                return _ensure_question_mark(f"Who can provide {rest}")
            if prefix == "agree who ":
                return _ensure_question_mark(f"Who {rest}")
            return _ensure_question_mark(f"{replacement}{rest}")

    return _ensure_question_mark(f"Can you clarify: {stripped[0].lower() + stripped[1:] if len(stripped) > 1 else stripped}")


def _severity_to_priority(severity: SeverityLevel, category: str) -> QuestionPriority:
    if severity == "Critical":
        return "Critical"
    if severity == "High":
        return "High"
    if severity == "Medium":
        return "High" if category in ("timeline", "budget", "scope") else "Medium"
    return "Low"


def _infer_category_from_text(text: str, req_map: Dict[str, RequirementItem], req_ids: Sequence[str]) -> str:
    for rid in req_ids:
        req = req_map.get(rid)
        if req and req.category:
            # Prefer non-generic categories if a conflict links objectives + timeline.
            norm = _normalize_category(req.category)
            if norm in ("timeline", "budget", "scope", "acceptance_criteria", "dependencies", "responsibilities"):
                return norm
    for rid in req_ids:
        req = req_map.get(rid)
        if req and req.category:
            return _normalize_category(req.category)

    lowered = (text or "").lower()
    if any(k in lowered for k in ("week", "day", "month", "deadline", "launch", "schedule", "timeline", "asap")):
        return "timeline"
    if any(k in lowered for k in ("budget", "cost", "price", "fee", "currency", "$", "£", "€")):
        return "budget"
    if any(k in lowered for k in ("accept", "sign-off", "sign off", "test", "done")):
        return "acceptance_criteria"
    if any(k in lowered for k in ("owner", "responsib", "who will", "hosting", "dns")):
        return "responsibilities"
    if any(k in lowered for k in ("photo", "asset", "depend", "access", "account", "credential")):
        return "dependencies"
    if any(k in lowered for k in ("exclude", "out of scope", "not included")):
        return "exclusions"
    if any(k in lowered for k in ("revision", "feedback", "round", "change request")):
        return "revision_limits"
    if any(k in lowered for k in ("approval", "written", "signatory", "confirm scope")):
        return "written_scope_confirmation"
    return "scope"


def _priority_for_requirement(req: RequirementItem) -> QuestionPriority:
    cat = _normalize_category(req.category)
    flagged = (req.verification.flagged_reason or "").lower()
    has_conflict_hint = any(k in flagged for k in ("conflict", "contradict", "mutually"))

    if has_conflict_hint:
        return "Critical"

    if req.status == "Unclear":
        if cat in ("timeline", "scope", "payment_tax_checkout"):
            return "Critical" if "unbounded" in flagged or cat == "timeline" else "High"
        if cat in ("budget", "acceptance_criteria", "written_scope_confirmation", "auth_security"):
            return "High"
        if cat in ("dependencies", "responsibilities", "exclusions", "revision_limits", "constraints", "content_assets", "hosting_deployment"):
            return "Medium"
        return "Medium"

    # Missing decisions
    if cat in ("acceptance_criteria", "budget", "timeline", "written_scope_confirmation"):
        return "High"
    if cat in ("responsibilities", "dependencies", "exclusions", "revision_limits", "scope", "payment_tax_checkout", "content_assets", "hosting_deployment", "architecture_integrations", "data_sources_pipelines", "metrics_kpis", "role_based_access", "target_platforms_os", "auth_security", "approval_workflow"):
        return "Medium"
    return "Low"


def _impact_phrase(category: str) -> str:
    return _CATEGORY_IMPACT_TEXT.get(category, f"{_humanize_category(category)} decisions")


def _extract_attr(item: Any, name: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(name, default)
    return getattr(item, name, default)


def _format_conflict_question(description: str, category: str) -> str:
    cleaned = _plain_language(description).rstrip(".")
    if category == "timeline":
        return _ensure_question_mark(
            f"Your request mentions different timing expectations ({cleaned}). Which launch date or timeline should we treat as firm, and is a phased release acceptable if needed"
        )
    if category == "budget":
        return _ensure_question_mark(
            f"There appear to be conflicting budget expectations ({cleaned}). Which budget cap and payment terms should we plan around"
        )
    if category == "scope":
        return _ensure_question_mark(
            f"There appear to be conflicting scope statements ({cleaned}). Which option should be included in this release"
        )
    return _ensure_question_mark(
        f"We noticed a potential conflict regarding {_humanize_category(category)} ({cleaned}). Which statement should we follow"
    )


def _format_blocker_question(blocker: CriticalBlocker, req_map: Dict[str, RequirementItem]) -> str:
    req = req_map.get(blocker.requirement_id) if blocker.requirement_id else None
    cat = _normalize_category(blocker.category or (req.category if req else "scope"))
    if req and req.clarification_needed:
        return _clarification_to_question(req.clarification_needed, cat)
    desc = _plain_language(blocker.description).rstrip(".")
    if cat == "written_scope_confirmation":
        return _MISSING_QUESTION_TEMPLATES["written_scope_confirmation"]
    if cat in _MISSING_QUESTION_TEMPLATES and len(desc.split()) <= 5:
        return _MISSING_QUESTION_TEMPLATES[cat]
    return _ensure_question_mark(
        f"Before work can be scheduled, could you clarify: {desc[0].lower() + desc[1:] if len(desc) > 1 else desc}"
    )


def _format_unsupported_question(diag: Any, category: str) -> str:
    desc = _plain_language(str(_extract_attr(diag, "description", "") or "")).rstrip(".")
    cat_label = _humanize_category(category)
    if desc:
        short = desc[0].lower() + desc[1:] if len(desc) > 1 else desc
        return _ensure_question_mark(
            f"Could you confirm whether this {cat_label} item is actually needed in the project: {short}"
        )
    return _ensure_question_mark(
        f"Could you clarify your exact expectations for {cat_label}, as this could not be confirmed from the request?"
    )


def _pick_better_question(existing: _CandidateQuestion, incoming: _CandidateQuestion) -> str:
    """Keep the clearer, more specific question wording when merging duplicates."""
    # Prefer contradiction / blocker wording over generic missing templates.
    if incoming.source_rank < existing.source_rank:
        return incoming.question
    if existing.source_rank < incoming.source_rank:
        return existing.question
    # Otherwise prefer the more specific wording (longer up to a sensible limit).
    if len(incoming.question) > len(existing.question) and len(incoming.question) <= 220:
        return incoming.question
    return existing.question


def _should_merge(a: _CandidateQuestion, b: _CandidateQuestion) -> bool:
    # 1. Overlapping requirement IDs where both focus on the same category or one is a
    #    single-requirement blocker/requirement refinement of the other.
    shared_reqs = a.requirement_ids & b.requirement_ids
    if shared_reqs:
        if a.category == b.category:
            return True
        # If one candidate only targets a single shared requirement, fold it into the broader one
        # as long as both are about the same concern (not two unrelated categories with separate issues).
        if (len(a.requirement_ids) == 1 or len(b.requirement_ids) == 1) and (
            a.source_rank in (0, 1) or b.source_rank in (0, 1)
        ):
            # Only merge if the single-req item's category matches OR the token sets overlap.
            if a.category == b.category or _jaccard(a.tokens, b.tokens) >= 0.25:
                return True

    # 2. Exact or near-identical wording.
    if a.question.strip().lower() == b.question.strip().lower():
        return True
    if _jaccard(a.tokens, b.tokens) >= 0.65:
        return True

    # 3. Same category and substantial topic overlap (even without shared req IDs).
    if a.category == b.category and _jaccard(a.tokens, b.tokens) >= 0.45:
        return True

    return False


def _merge_candidates(candidates: List[_CandidateQuestion]) -> List[_CandidateQuestion]:
    """Deterministically deduplicate overlapping questions."""
    # Sort first so higher-priority, higher-urgency candidates become merge anchors.
    ordered = sorted(
        candidates,
        key=lambda c: (
            _PRIORITY_RANK[c.priority],
            c.source_rank,
            _CATEGORY_IMPACT_RANK.get(c.category, 50),
            c.category,
            tuple(sorted(c.requirement_ids)),
            c.question.lower(),
        ),
    )

    merged: List[_CandidateQuestion] = []
    for item in ordered:
        match: Optional[_CandidateQuestion] = None
        for existing in merged:
            if _should_merge(existing, item):
                match = existing
                break

        if match is None:
            merged.append(
                _CandidateQuestion(
                    priority=item.priority,
                    category=item.category,
                    question=item.question,
                    reason_parts=list(item.reason_parts),
                    requirement_ids=set(item.requirement_ids),
                    source_rank=item.source_rank,
                    tokens=set(item.tokens),
                    is_protected=item.is_protected,
                )
            )
        else:
            if _PRIORITY_RANK[item.priority] < _PRIORITY_RANK[match.priority]:
                match.priority = item.priority
            match.question = _pick_better_question(match, item)
            match.source_rank = min(match.source_rank, item.source_rank)
            match.requirement_ids.update(item.requirement_ids)
            match.tokens.update(item.tokens)
            match.is_protected = match.is_protected or item.is_protected
            for part in item.reason_parts:
                if part not in match.reason_parts:
                    match.reason_parts.append(part)

    return merged


def _build_reason(candidate: _CandidateQuestion) -> str:
    # Keep the reason concise and understandable (no internal jargon).
    parts = [p.rstrip(".") for p in candidate.reason_parts if p.strip()]
    summary = "; ".join(parts[:2])
    if not summary:
        summary = f"Clarifies {_impact_phrase(candidate.category)}"
    if len(parts) > 2:
        summary = f"{summary} (+{len(parts) - 2} related item{'s' if len(parts) - 2 > 1 else ''})"
    return f"{summary}."


def generate_questions(
    requirements: List[RequirementItem],
    contradictions: List[ContradictionItem],
    critical_blockers: List[CriticalBlocker],
    *,
    unsupported_candidates: Optional[Sequence[Any]] = None,
    unresolved_contradictions: Optional[Sequence[Any]] = None,
    max_questions: int = DEFAULT_MAX_QUESTIONS,
) -> List[ClarificationQuestion]:
    """Generate prioritised, deduplicated clarification questions without inventing facts.

    Preserves the shared foundation signature:
        generate_questions(requirements, contradictions, critical_blockers)

    Optional keyword-only parameters allow downstream pipelines to include
    extraction reliability diagnostics without inventing requirements or
    altering the shared API contract.
    """
    if max_questions < 0:
        raise ValueError("max_questions must be non-negative.")

    req_map: Dict[str, RequirementItem] = {r.id: r for r in requirements}
    candidates: List[_CandidateQuestion] = []

    # Track requirement IDs already covered by an open contradiction so we only add
    # extra category questions when genuinely helpful.
    contradicted_categories: Set[str] = set()

    # 1. Verified or open contradictions (highest urgency).
    for conflict in contradictions:
        if conflict.resolution_status == "Resolved":
            continue
        valid_ids = {rid for rid in conflict.requirement_ids if rid in req_map}
        category = _infer_category_from_text(conflict.description, req_map, list(conflict.requirement_ids))
        contradicted_categories.add(category)
        priority = _severity_to_priority(conflict.severity, category)
        question_text = _format_conflict_question(conflict.description, category)
        candidates.append(
            _CandidateQuestion(
                priority=priority,
                category=category,
                question=question_text,
                reason_parts=[f"Resolves conflict {conflict.id} impacting {_impact_phrase(category)}"],
                requirement_ids=valid_ids,
                source_rank=0,
                tokens=_tokenize(question_text + " " + conflict.description),
                is_protected=(priority == "Critical"),
            )
        )

    # 2. Unresolved contradiction candidates (optional diagnostic input).
    for unresolved in unresolved_contradictions or []:
        if _extract_attr(unresolved, "resolution_status", "") == "Resolved":
            continue
        uid = str(_extract_attr(unresolved, "id", "UCON"))
        desc = str(_extract_attr(unresolved, "description", "") or "")
        reason_raw = str(_extract_attr(unresolved, "reason", "") or "")
        severity = _extract_attr(unresolved, "severity", "Medium")
        cats = list(_extract_attr(unresolved, "requirement_categories", []) or [])
        linked_ids = [rid for rid in (_extract_attr(unresolved, "linked_requirement_ids", []) or []) if rid in req_map]
        category = _normalize_category(cats[0]) if cats else _infer_category_from_text(desc, req_map, linked_ids)
        is_conditional = any(
            k in reason_raw.lower() for k in ("conditional alternative", "conditional extension", "flexible preference")
        )
        priority = "High" if is_conditional and category in ("timeline", "budget") else _severity_to_priority(severity if severity in _PRIORITY_RANK else "Medium", category)
        if is_conditional and linked_ids:
            linked_req = req_map[linked_ids[0]]
            question_text = _build_contextual_question(linked_req, category, requirements) or (
                f"What conditions would justify extending the {category} beyond your initial target?"
            )
            reason_line = f"Clarifies conditional extension ({uid}) impacting {_impact_phrase(category)}"
        else:
            question_text = _format_conflict_question(desc, category)
            reason_line = f"Clarifies potential conflict {uid} impacting {_impact_phrase(category)}"
        candidates.append(
            _CandidateQuestion(
                priority=priority,
                category=category,
                question=question_text,
                reason_parts=[reason_line],
                requirement_ids=set(linked_ids),
                source_rank=0,
                tokens=_tokenize(question_text + " " + desc),
                is_protected=(priority == "Critical"),
            )
        )

    # 3. Critical blockers.
    for blocker in critical_blockers:
        valid_ids = {blocker.requirement_id} if blocker.requirement_id and blocker.requirement_id in req_map else set()
        cat = _normalize_category(blocker.category)
        priority: QuestionPriority = "Critical" if cat in _CRITICAL_BLOCKER_CATEGORIES else "High"
        question_text = _format_blocker_question(blocker, req_map)
        impact_note = _plain_language(blocker.impact).rstrip(".") if blocker.impact else _impact_phrase(cat)
        candidates.append(
            _CandidateQuestion(
                priority=priority,
                category=cat,
                question=question_text,
                reason_parts=[f"Unblocks {blocker.id}: {impact_note}"],
                requirement_ids=valid_ids,
                source_rank=1,
                tokens=_tokenize(question_text + " " + blocker.description),
                is_protected=(priority == "Critical"),
            )
        )

    # 4. Unsupported / unverified extraction diagnostics (never assumed as confirmed scope).
    for diag in unsupported_candidates or []:
        if _extract_attr(diag, "promoted_to_confirmed", False) is True:
            continue
        diag_id = str(_extract_attr(diag, "id", "DIAG"))
        cat = _normalize_category(str(_extract_attr(diag, "category", "scope") or "scope"))
        desc = str(_extract_attr(diag, "description", "") or "")
        question_text = _format_unsupported_question(diag, cat)
        priority: QuestionPriority = "High" if cat in ("timeline", "budget", "scope", "payment_tax_checkout") else "Medium"
        candidates.append(
            _CandidateQuestion(
                priority=priority,
                category=cat,
                question=question_text,
                reason_parts=[f"Verifies unconfirmed item ({diag_id}) affecting {_impact_phrase(cat)}"],
                requirement_ids=set(),
                source_rank=2,
                tokens=_tokenize(question_text + " " + desc),
                is_protected=False,
            )
        )

    # 5. Unclear and Missing requirements.
    for req in requirements:
        if req.status == "Confirmed":
            continue
        cat = _normalize_category(req.category)
        priority = _priority_for_requirement(req)
        source_rank = 3 if req.status == "Unclear" else 4

        contextual = _build_contextual_question(req, cat, requirements)
        if contextual:
            question_text = contextual
        elif req.clarification_needed and req.clarification_needed.strip():
            question_text = _clarification_to_question(req.clarification_needed, cat)
        elif req.status == "Unclear":
            desc = _plain_language(req.description).rstrip(".")
            if desc and not desc.lower().startswith("partially covered by "):
                short = desc[0].lower() + desc[1:] if len(desc) > 1 else desc
                question_text = _ensure_question_mark(
                    f"Could you clarify what you expect for {_humanize_category(cat)} regarding: {short}"
                )
            else:
                question_text = _MISSING_QUESTION_TEMPLATES.get(
                    cat,
                    f"What specific details should we confirm for {_humanize_category(cat)}?",
                )
        else:
            question_text = _MISSING_QUESTION_TEMPLATES.get(
                cat,
                f"What specific details should we confirm for {_humanize_category(cat)}?",
            )

        status_label = "Unclear detail" if req.status == "Unclear" else "Missing decision"
        reason = f"{status_label} ({req.id}) affecting {_impact_phrase(cat)}"
        candidates.append(
            _CandidateQuestion(
                priority=priority,
                category=cat,
                question=question_text,
                reason_parts=[reason],
                requirement_ids={req.id},
                source_rank=source_rank,
                tokens=_tokenize(question_text + " " + (req.clarification_needed or "")),
                is_protected=(priority == "Critical" and cat in contradicted_categories),
            )
        )

    merged = _merge_candidates(candidates)

    # Final deterministic sort.
    merged.sort(
        key=lambda c: (
            _PRIORITY_RANK[c.priority],
            c.source_rank,
            _CATEGORY_IMPACT_RANK.get(c.category, 50),
            c.category,
            tuple(sorted(c.requirement_ids)),
            c.question.lower(),
        )
    )

    if max_questions == 0:
        return []

    # Keep the list short while never dropping critical contradiction/blocker questions.
    selected: List[_CandidateQuestion] = []
    for item in merged:
        if len(selected) < max_questions or item.is_protected:
            selected.append(item)

    return [
        ClarificationQuestion(
            id=f"Q-{idx:03d}",
            priority=item.priority,
            category=item.category,
            question=item.question,
            reason=_build_reason(item),
            requirement_ids=sorted(item.requirement_ids),
            status="Open",
        )
        for idx, item in enumerate(selected, start=1)
    ]
