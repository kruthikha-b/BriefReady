"""Extensible adaptive project-type and requirement-dimension configuration.

Dimension profiles serve as contextual GUIDELINES, not mandatory checklists:
- Core scoping dimensions are broadly applicable unless the AI explicitly marks
  one non-applicable for a specific request.
- Project-specific optional dimensions default to required=False unless the
  client request genuinely triggers them or the AI marks them applicable.
- Custom project-specific dimensions beyond predefined profiles are allowed
  when grounded in the client request.
- Cross-category coverage rules prevent false Missing items when evidence is
  already present under another requirement category.
"""

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from app.schemas import ApplicableDimension, RequirementItem

GENERAL_FALLBACK_PROJECT_TYPE = "General Software / Digital Project"


@dataclass(frozen=True)
class DimensionSpec:
    """Internal dimension definition including applicability guidelines and prompt hint."""

    key: str
    label: str
    reason: str
    required: bool = True
    prompt_hint: str = ""
    applicability_triggers: Tuple[str, ...] = ()

    def to_applicable_dimension(
        self,
        *,
        required_override: Optional[bool] = None,
        reason_override: Optional[str] = None,
    ) -> ApplicableDimension:
        return ApplicableDimension(
            key=self.key,
            label=self.label,
            required=self.required if required_override is None else required_override,
            reason=reason_override or self.reason,
        )


@dataclass(frozen=True)
class ProjectProfile:
    """Defines a canonical project type, matching aliases, and project-specific guidelines."""

    name: str
    aliases: Tuple[str, ...]
    specific_dimensions: Tuple[DimensionSpec, ...]


# Core brief dimensions shared across projects (aligned with docs/api-contract.md).
COMMON_DIMENSIONS: Tuple[DimensionSpec, ...] = (
    DimensionSpec(
        key="objectives",
        label="Objectives",
        reason="Core business goal and desired outcome required for all projects.",
        prompt_hint="Explicit business goals, target audience, or problem statement.",
    ),
    DimensionSpec(
        key="scope",
        label="Scope",
        reason="Defines overall project boundaries and in-scope work.",
        prompt_hint="High-level scope boundaries and explicitly included pages/modules.",
    ),
    DimensionSpec(
        key="features",
        label="Features & Deliverables",
        reason="Functional requirements and explicitly requested deliverables.",
        prompt_hint="Explicitly requested features, user flows, and deliverables only.",
    ),
    DimensionSpec(
        key="constraints",
        label="Constraints & Non-Functional Requirements",
        reason="Technical, performance, quality, security, and platform limits.",
        prompt_hint="Performance, security, browser/device, accessibility, or tech stack limits.",
    ),
    DimensionSpec(
        key="budget",
        label="Budget",
        reason="Financial ceiling, currency, and commercial scope boundary.",
        prompt_hint="Explicit budget, cap, estimate, range, currency, or fee exclusions.",
    ),
    DimensionSpec(
        key="timeline",
        label="Timeline & Deadlines",
        reason="Target launch dates, milestones, and schedule constraints.",
        prompt_hint="Deadlines, preferred launch dates, conditional extensions, or urgent timing terms.",
    ),
    DimensionSpec(
        key="responsibilities",
        label="Roles & Responsibilities",
        reason="Clarifies client vs. delivery-team ownership across workstreams.",
        prompt_hint="Who owns development, copy, media, QA, setup, maintenance, and approvals.",
    ),
    DimensionSpec(
        key="dependencies",
        label="Client-Side Dependencies",
        reason="External accounts, assets, APIs, and access needed from the client.",
        prompt_hint="Assets, credentials, third-party accounts, approvals, or inputs owned by the client.",
    ),
    DimensionSpec(
        key="acceptance_criteria",
        label="Acceptance Criteria & Definition of Done",
        reason="Objective sign-off standards confirming each deliverable is complete.",
        prompt_hint="Measurable pass/fail criteria, test expectations, or definition of done.",
    ),
    DimensionSpec(
        key="exclusions",
        label="Scope Exclusions",
        reason="Prevents unbudgeted scope creep by explicitly listing out-of-scope items.",
        prompt_hint="Items explicitly stated as out of scope or deferred.",
    ),
    DimensionSpec(
        key="revision_limits",
        label="Revision Limits",
        reason="Bounds design and implementation feedback rounds.",
        prompt_hint="Maximum included revision rounds, feedback windows, or change-request rules.",
    ),
    DimensionSpec(
        key="written_scope_confirmation",
        label="Written Scope Confirmation",
        reason="Separate written scope approval workflow step before execution, not a technical deliverable.",
        prompt_hint="Sign-off process, authorized approver, or written confirmation requirement.",
    ),
)

_CONTENT_ASSETS_DIM = DimensionSpec(
    key="content_assets",
    label="Content & Asset Ownership",
    reason="Clarifies ownership and delivery schedule for copy, media, and brand assets.",
    required=True,
    prompt_hint="Who supplies and owns text copy, photos, videos, logos, and icons.",
    applicability_triggers=("photo", "image", "logo", "copy", "content", "video", "brand asset", "media"),
)

PROJECT_PROFILES: Dict[str, ProjectProfile] = {
    "Website Development": ProjectProfile(
        name="Website Development",
        aliases=("website", "web site", "marketing site", "landing page", "company site", "portfolio", "web development"),
        specific_dimensions=(
            _CONTENT_ASSETS_DIM,
            DimensionSpec(
                key="seo_accessibility",
                label="SEO & Accessibility",
                reason="Applicable when search optimization or accessibility targets are requested or expected.",
                required=False,
                prompt_hint="Explicit SEO deliverables (meta tags, sitemap) or accessibility standard (e.g. WCAG).",
                applicability_triggers=("seo", "search engine", "sitemap", "meta tag", "accessibility", "wcag", "aria", "screen reader"),
            ),
            DimensionSpec(
                key="hosting_deployment",
                label="Hosting, Domain & Deployment",
                reason="Websites need clarity on domain DNS, hosting provider, SSL, and launch ownership.",
                required=True,
                prompt_hint="Who owns domain, hosting, DNS, CMS editing, and launch deployment.",
                applicability_triggers=("host", "hosting", "domain", "dns", "deploy", "ssl", "cms", "server"),
            ),
            DimensionSpec(
                key="responsive_browsers",
                label="Responsive & Browser Support",
                reason="Defines supported devices, breakpoints, and browser targets.",
                required=True,
                prompt_hint="Desktop/tablet/mobile support and required browser compatibility.",
                applicability_triggers=("desktop", "mobile", "tablet", "responsive", "browser", "chrome", "safari", "firefox", "edge"),
            ),
        ),
    ),
    "E-Commerce": ProjectProfile(
        name="E-Commerce",
        aliases=("e-commerce", "ecommerce", "online store", "online storefront", "shop", "checkout", "marketplace", "storefront"),
        specific_dimensions=(
            _CONTENT_ASSETS_DIM,
            DimensionSpec(
                key="payment_tax_checkout",
                label="Payments, Taxes & Checkout",
                reason="E-commerce requires explicit payment gateway, currency, tax, and refund rules.",
                required=True,
                prompt_hint="Payment provider, currencies, taxes, discounts, receipts, and refund rules.",
                applicability_triggers=("stripe", "paypal", "checkout", "payment", "pay ", "billing", "tax", "refund", "currency", "invoice"),
            ),
            DimensionSpec(
                key="catalog_inventory",
                label="Product Catalog & Inventory",
                reason="Defines SKU count, variants, inventory tracking, and data import source.",
                required=True,
                prompt_hint="Number of products, variants, stock tracking, and catalog migration source.",
                applicability_triggers=("product", "catalog", "inventory", "stock", "sku", "variant", "category"),
            ),
            DimensionSpec(
                key="shipping_fulfillment",
                label="Fulfilment, Delivery & Pickup",
                reason=(
                    "For physical-product e-commerce, fulfilment options (shipping, local delivery, "
                    "or pickup) must be clarified without assuming shipping is required."
                ),
                required=False,
                prompt_hint="Whether fulfilment is shipping, local delivery, pickup, or digital-only; zones, rates, and returns if applicable.",
                applicability_triggers=("ship", "shipping", "delivery", "carrier", "fulfill", "fulfil", "pickup", "tracking", "returns"),
            ),
            DimensionSpec(
                key="legal_compliance",
                label="Legal & Privacy Compliance",
                reason="Applicable when compliance policies, PCI, GDPR, or regulated data are implicated.",
                required=False,
                prompt_hint="Terms, privacy policy, cookie consent, PCI/GDPR or regional requirements.",
                applicability_triggers=("gdpr", "pci", "hipaa", "privacy", "terms", "cookie", "compliance", "legal", "consent"),
            ),
        ),
    ),
    "Mobile Application": ProjectProfile(
        name="Mobile Application",
        aliases=("mobile app", "mobile application", "ios", "android", "react native", "flutter", "native app"),
        specific_dimensions=(
            DimensionSpec(
                key="target_platforms_os",
                label="Target Platforms & OS Versions",
                reason="Mobile apps require explicit iOS/Android targets and minimum OS versions.",
                required=True,
                prompt_hint="iOS, Android, cross-platform vs native, tablet support, and min OS versions.",
                applicability_triggers=("ios", "android", "iphone", "ipad", "react native", "flutter", "os version"),
            ),
            DimensionSpec(
                key="offline_push_capabilities",
                label="Offline Mode & Push Notifications",
                reason="Applicable only when offline usage or push notifications are requested or relevant.",
                required=False,
                prompt_hint="Offline caching/sync, push notifications, deep links, or background tasks.",
                applicability_triggers=("offline", "sync", "push", "notification", "alert", "background"),
            ),
            DimensionSpec(
                key="app_store_submission",
                label="App Store Submission & Ownership",
                reason="Clarifies developer accounts, store review, and release responsibilities.",
                required=True,
                prompt_hint="Apple/Google developer account ownership, store assets, and review handling.",
                applicability_triggers=("app store", "play store", "google play", "testflight", "store submission", "publish"),
            ),
            DimensionSpec(
                key="device_permissions",
                label="Device Hardware & Permissions",
                reason="Applicable only when camera, GPS, biometrics, sensors, or Bluetooth are needed.",
                required=False,
                prompt_hint="Explicit hardware APIs, permissions, or sensor dependencies.",
                applicability_triggers=("camera", "qr", "scan", "gps", "location", "biometric", "bluetooth", "sensor", "microphone", "nfc"),
            ),
        ),
    ),
    "Software Development": ProjectProfile(
        name="Software Development",
        aliases=("software", "software development", "web app", "saas", "api", "backend", "platform", "system", "custom software", "internal tool"),
        specific_dimensions=(
            DimensionSpec(
                key="architecture_integrations",
                label="Architecture & Third-Party Integrations",
                reason="Applicable when external APIs, legacy systems, ERP/CRM, or SSO are mentioned.",
                required=False,
                prompt_hint="Required third-party APIs, legacy systems, SSO, webhooks, or tech constraints.",
                applicability_triggers=("api", "integrat", "webhook", "erp", "crm", "sso", "legacy", "third-party", "sync"),
            ),
            DimensionSpec(
                key="auth_security",
                label="Authentication & Security",
                reason="Defines login flows, user roles, encryption, and security targets.",
                required=True,
                prompt_hint="Auth method, MFA, user roles, permissions, audit logging, or security requirements.",
                applicability_triggers=("auth", "login", "sign in", "mfa", "password", "role", "security", "encrypt", "permission"),
            ),
            DimensionSpec(
                key="data_model_migration",
                label="Data Ownership & Migration",
                reason="Applicable when legacy data import, migration, retention, or backups are needed.",
                required=False,
                prompt_hint="Legacy data import/migration, retention policy, backups, and data ownership.",
                applicability_triggers=("migrat", "import", "legacy data", "backup", "retention", "archive"),
            ),
            DimensionSpec(
                key="deployment_environments",
                label="Environments & Operations",
                reason="Defines hosting, staging/production environments, monitoring, and handoff.",
                required=True,
                prompt_hint="Cloud/on-prem hosting, CI/CD, staging vs prod, SLA, and post-launch support.",
                applicability_triggers=("cloud", "aws", "gcp", "azure", "deploy", "staging", "production", "sla", "on-prem", "hosting"),
            ),
        ),
    ),
    "Dashboard & Analytics": ProjectProfile(
        name="Dashboard & Analytics",
        aliases=("dashboard", "analytics", "admin panel", "admin dashboard", "bi", "reporting", "internal dashboard"),
        specific_dimensions=(
            DimensionSpec(
                key="data_sources_pipelines",
                label="Data Sources & Refresh Cadence",
                reason="Dashboards depend on source systems, data quality, and refresh frequency.",
                required=True,
                prompt_hint="Input databases/APIs/CSVs, real-time vs scheduled refresh, and data ownership.",
                applicability_triggers=("database", "postgres", "mysql", "mongo", "csv", "api", "sheet", "warehouse", "real-time", "refresh"),
            ),
            DimensionSpec(
                key="metrics_kpis",
                label="Metrics, KPIs & Definitions",
                reason="Prevents ambiguity over metric formulas, date ranges, and aggregations.",
                required=True,
                prompt_hint="Exact KPIs, formulas, filters, time zones, and visualization types.",
                applicability_triggers=("metric", "kpi", "sales", "revenue", "churn", "active account", "conversion", "total", "chart", "analytics"),
            ),
            DimensionSpec(
                key="role_based_access",
                label="User Roles & Data Access",
                reason="Internal/analytics views require clear access permissions per role.",
                required=True,
                prompt_hint="Who can view, edit, filter, or manage records and admin permissions.",
                applicability_triggers=("role", "admin", "permission", "access", "internal", "team", "staff", "viewer"),
            ),
            DimensionSpec(
                key="export_reporting",
                label="Exports & Scheduled Reports",
                reason="Applicable only when downloadable exports, scheduled emails, or report sharing are requested.",
                required=False,
                prompt_hint="Explicit CSV/PDF export, scheduled emails, alerts, or audit trail needs.",
                applicability_triggers=("export", "csv", "pdf", "download", "scheduled report", "email report", "share report"),
            ),
        ),
    ),
    "UI/UX Design": ProjectProfile(
        name="UI/UX Design",
        aliases=("ui/ux", "ui design", "ux design", "design", "wireframe", "figma", "prototype", "redesign", "design system"),
        specific_dimensions=(
            _CONTENT_ASSETS_DIM,
            DimensionSpec(
                key="design_deliverables_handoff",
                label="Design Deliverables & Dev Handoff",
                reason="Clarifies Figma/source files, screen count, design system, and handoff format.",
                required=True,
                prompt_hint="Wireframes, high-fidelity screens, design tokens/system, source files, and handoff.",
                applicability_triggers=("figma", "wireframe", "mockup", "screen", "design system", "handoff", "source file"),
            ),
            DimensionSpec(
                key="user_research_testing",
                label="User Research & Usability Testing",
                reason="Applicable only when discovery research, interviews, or usability testing are expected.",
                required=False,
                prompt_hint="Explicit research, user interviews, A/B or usability testing expectations.",
                applicability_triggers=("research", "interview", "usability", "a/b", "persona", "user test"),
            ),
            DimensionSpec(
                key="brand_guidelines",
                label="Brand Guidelines & Visual Direction",
                reason="Identifies existing brand kits, typography, color palettes, and references.",
                required=True,
                prompt_hint="Existing brand assets, style guides, or concrete visual references.",
                applicability_triggers=("brand", "style guide", "typography", "color", "palette", "logo"),
            ),
            DimensionSpec(
                key="prototype_interactivity",
                label="Prototype Scope & Fidelity",
                reason="Applicable only when interactive prototypes, motion specs, or theme variants are mentioned.",
                required=False,
                prompt_hint="Interactive prototype flows, motion specs, light/dark modes, or breakpoints.",
                applicability_triggers=("prototype", "clickable", "interactive", "animation", "motion", "dark mode"),
            ),
        ),
    ),
    GENERAL_FALLBACK_PROJECT_TYPE: ProjectProfile(
        name=GENERAL_FALLBACK_PROJECT_TYPE,
        aliases=("general", "other", "unknown", "digital project", "custom"),
        specific_dimensions=(
            DimensionSpec(
                key="deliverable_format",
                label="Deliverable Format & Handoff",
                reason="Defines the concrete artifacts delivered and how they will be handed over.",
                required=True,
                prompt_hint="Expected output formats, documentation, source ownership, and handover method.",
            ),
            DimensionSpec(
                key="target_users_context",
                label="Target Users & Operating Context",
                reason="Clarifies who uses the output and in what environment.",
                required=True,
                prompt_hint="Intended users, scale, platform, and operating environment.",
            ),
            DimensionSpec(
                key="approval_workflow",
                label="Approval Workflow & Stakeholders",
                reason="Identifies decision-makers and review milestones.",
                required=True,
                prompt_hint="Key stakeholders, review checkpoints, and final approval owner.",
            ),
        ),
    ),
}

# Cross-category semantic coverage patterns so evidence captured under one dimension
# prevents falsely declaring another related dimension wholly Missing.
CROSS_CATEGORY_COVERAGE_PATTERNS: Dict[str, Tuple[re.Pattern[str], ...]] = {
    "objectives": (
        re.compile(
            r"\b(online\s+storefront|online\s+store|e-?commerce\s+(?:site|store|platform)|"
            r"web\s+app(?:lication)?|mobile\s+app(?:lication)?|internal\s+(?:web\s+)?dashboard|"
            r"analytics\s+dashboard|admin\s+dashboard|booking\s+(?:website|portal|app)|"
            r"company\s+website|marketing\s+website|portfolio\s+website|customer\s+portal)\b",
            re.IGNORECASE,
        ),
    ),
    "payment_tax_checkout": (
        re.compile(r"\b(stripe|paypal|checkout|payment|payments|billing|credit\s+card|pay\s+online|refund|tax|invoice)\b", re.IGNORECASE),
    ),
    "content_assets": (
        re.compile(r"\b(product\s+photos?|photos?|images?|logos?|brand\s+assets?|product\s+descriptions?|copywriting|copy|videos?)\b", re.IGNORECASE),
    ),
    "responsibilities": (
        re.compile(
            r"\b(client(?:-provided|\s+will\s+provide|\s+provides?|\s+supplies?|\s+owns?)|"
            r"we\s+will\s+(?:provide|supply|handle|manage)|our\s+team\s+(?:will|can)|"
            r"might\s+handle|handled\s+by|owned\s+by|responsible\s+for|provided\s+by\s+(?:the\s+)?client)\b",
            re.IGNORECASE,
        ),
    ),
    "catalog_inventory": (
        re.compile(r"\b(stock\s+levels?|inventory|product\s+catalog|catalog|sku|variants?|filter\s+by\s+category|products?)\b", re.IGNORECASE),
    ),
    "metrics_kpis": (
        re.compile(r"\b(monthly\s+sales|sales\s+totals?|weekly\s+revenue|revenue|churn\s+rate|churn|active\s+accounts?|conversion\s+rate|kpis?|metrics?|analytics|totals?)\b", re.IGNORECASE),
    ),
    "scope": (
        re.compile(
            r"\b(home\s+page|about\s+page|pricing\s+page|contact\s+page|landing\s+page|\w+\s+page|"
            r"pages?|storefront|dashboard|calculator|admin\s+panel|portal|booking\s+website)\b",
            re.IGNORECASE,
        ),
    ),
    "responsive_browsers": (
        re.compile(r"\b(desktop\s+and\s+mobile|mobile\s+and\s+desktop|responsive|desktop|tablet|mobile|chrome|safari|firefox|edge|browser)\b", re.IGNORECASE),
    ),
    "target_platforms_os": (
        re.compile(r"\b(ios|android|iphone|ipad|react\s+native|flutter)\b", re.IGNORECASE),
    ),
    "data_sources_pipelines": (
        re.compile(r"\b(postgresql|postgres|mysql|mongodb|database|csv|google\s+sheets?|data\s+warehouse)\b", re.IGNORECASE),
    ),
    "hosting_deployment": (
        re.compile(r"\b(hosting|domain|dns|aws|gcp|azure|vercel|render|netlify|deploy|deployment)\b", re.IGNORECASE),
    ),
}

# Lookup maps for O(1) dimension specs and prompt hints keyed by dimension key.
DIMENSION_SPECS: Dict[str, DimensionSpec] = {}
DIMENSION_HINTS: Dict[str, str] = {}
for _spec in COMMON_DIMENSIONS:
    DIMENSION_SPECS[_spec.key] = _spec
    DIMENSION_HINTS[_spec.key] = _spec.prompt_hint
for _profile in PROJECT_PROFILES.values():
    for _spec in _profile.specific_dimensions:
        DIMENSION_SPECS.setdefault(_spec.key, _spec)
        DIMENSION_HINTS.setdefault(_spec.key, _spec.prompt_hint)


def normalize_dimension_key(raw_key: str) -> str:
    """Normalize a custom or predefined dimension key to safe snake_case."""
    cleaned = re.sub(r"[^a-z0-9]+", "_", (raw_key or "").strip().lower()).strip("_")
    return cleaned


def _humanize_dimension_key(key: str) -> str:
    return key.replace("_", " ").title()


def register_project_profile(profile: ProjectProfile) -> None:
    """Register or override a project profile to extend adaptive classification."""
    PROJECT_PROFILES[profile.name] = profile
    for spec in profile.specific_dimensions:
        DIMENSION_SPECS.setdefault(spec.key, spec)
        DIMENSION_HINTS.setdefault(spec.key, spec.prompt_hint)


def normalize_project_type(raw_name: str) -> str:
    """Map free-form model labels to canonical project types, falling back safely."""
    cleaned = " ".join(raw_name.strip().split())
    if not cleaned:
        return GENERAL_FALLBACK_PROJECT_TYPE

    lowered = cleaned.lower()
    for canonical, profile in PROJECT_PROFILES.items():
        if lowered == canonical.lower():
            return canonical

    alias_pairs: List[Tuple[str, str]] = []
    for canonical, profile in PROJECT_PROFILES.items():
        if canonical == GENERAL_FALLBACK_PROJECT_TYPE:
            continue
        for alias in profile.aliases:
            alias_pairs.append((alias, canonical))
    alias_pairs.sort(key=lambda item: len(item[0]), reverse=True)

    for alias, canonical in alias_pairs:
        if alias in lowered:
            return canonical

    return GENERAL_FALLBACK_PROJECT_TYPE


def build_applicable_dimensions(project_types: Sequence[str]) -> List[ApplicableDimension]:
    """Assemble guideline dimensions with deduplication for hybrid projects.

    Project-specific optional dimensions default to required=False until the
    client request or AI contextual assessment indicates they apply.
    """
    normalized_types: List[str] = []
    for pt in project_types:
        canonical = normalize_project_type(pt)
        if canonical not in normalized_types:
            normalized_types.append(canonical)

    if not normalized_types:
        normalized_types = [GENERAL_FALLBACK_PROJECT_TYPE]

    ordered_keys: List[str] = []
    specs_by_key: Dict[str, DimensionSpec] = {}
    sources_by_key: Dict[str, List[str]] = {}

    for spec in COMMON_DIMENSIONS:
        ordered_keys.append(spec.key)
        specs_by_key[spec.key] = spec
        sources_by_key[spec.key] = []

    for pt in normalized_types:
        profile = PROJECT_PROFILES.get(pt, PROJECT_PROFILES[GENERAL_FALLBACK_PROJECT_TYPE])
        for spec in profile.specific_dimensions:
            if spec.key not in specs_by_key:
                ordered_keys.append(spec.key)
                specs_by_key[spec.key] = spec
                sources_by_key[spec.key] = [profile.name]
            elif profile.name not in sources_by_key[spec.key]:
                sources_by_key[spec.key].append(profile.name)

    result: List[ApplicableDimension] = []
    for key in ordered_keys:
        spec = specs_by_key[key]
        sources = sources_by_key[key]
        if sources:
            reason = f"{spec.reason} (Guideline for: {', '.join(sources)})"
        else:
            reason = spec.reason
        result.append(spec.to_applicable_dimension(reason_override=reason))

    return result


def _is_triggered_in_text(spec: DimensionSpec, text: str) -> bool:
    if not spec.applicability_triggers:
        return False
    lowered = text.lower()
    for trigger in spec.applicability_triggers:
        if trigger.endswith(" "):
            if trigger in lowered:
                return True
        elif len(trigger) <= 4:
            if re.search(rf"\b{re.escape(trigger)}\b", lowered):
                return True
        elif trigger in lowered:
            return True
    return False


# Essential project-planning dimensions that must NOT be marked Not Applicable
# merely because the client omitted them from the initial request.
# (exclusions and revision_limits also remain protected against absence-only rationales
# via _is_absence_only_reason, while allowing genuine domain-irrelevance explanations.)
ESSENTIAL_PLANNING_DIMENSIONS = frozenset(
    {
        "objectives",
        "scope",
        "features",
        "budget",
        "timeline",
        "responsibilities",
        "dependencies",
        "acceptance_criteria",
    }
)

_ABSENCE_ONLY_REASON_PATTERN = re.compile(
    r"\b("
    r"not\s+mentioned|not\s+stated|not\s+specified|not\s+provided|not\s+discussed|"
    r"not\s+included\s+in\s+(?:the\s+)?request|no\s+mention|absent|missing|"
    r"didn['’]t\s+mention|did\s+not\s+mention|nothing\s+about|unspecified|omitted"
    r")\b",
    re.IGNORECASE,
)

_PHYSICAL_GOODS_PATTERN = re.compile(
    r"\b("
    r"ceramics?|pottery|handmade|artisan|physical\s+(?:goods|products?|items?)|"
    r"clothing|apparel|t-?shirts?|shoes|footwear|furniture|jewel(?:ry|lery)|"
    r"candles?|bakery|baked\s+goods|merch(?:andise)?|crafts?|prints?|posters?|"
    r"flowers?|bouquets?|gifts?|books?|toys?|cosmetics?|skincare|food|"
    r"coffee\s+beans?|tea|bags?|accessories|hardware|appliances?|goods"
    r")\b",
    re.IGNORECASE,
)

_DIGITAL_ONLY_PATTERN = re.compile(
    r"\b("
    r"digital[- ]only|digital\s+downloads?|e-?books?|pdf\s+only|virtual\s+only|"
    r"software\s+licen[cs]es?|online\s+courses?|no\s+shipping"
    r")\b",
    re.IGNORECASE,
)


def _is_absence_only_reason(reason: str) -> bool:
    """Return True when a Not-Applicable rationale only cites absence in the request."""
    cleaned = (reason or "").strip()
    if not cleaned:
        return True
    # Only treat as a genuine domain-irrelevance reason if it doesn't rely solely on absence.
    return bool(_ABSENCE_ONLY_REASON_PATTERN.search(cleaned))


def _is_physical_ecommerce(request_text: str, active_dimension_keys: set[str]) -> bool:
    """Detect physical-product e-commerce context without assuming shipping is required."""
    is_ecommerce = "payment_tax_checkout" in active_dimension_keys or "catalog_inventory" in active_dimension_keys
    if not is_ecommerce:
        return False
    if _DIGITAL_ONLY_PATTERN.search(request_text):
        return False
    return bool(_PHYSICAL_GOODS_PATTERN.search(request_text))


def evaluate_contextual_dimensions(
    request_text: str,
    base_dimensions: Sequence[ApplicableDimension],
    raw_requirement_categories: Iterable[str],
    assessments: Optional[Sequence[object]] = None,
) -> List[ApplicableDimension]:
    """Refine guideline dimensions against the specific client request.

    - Distinguishes missing information from genuinely irrelevant dimensions:
      absence of a client statement alone is NEVER sufficient to mark an essential
      or relevant planning dimension Not Applicable.
    - For physical-product e-commerce requests, activates fulfilment/delivery/pickup
      contextually without assuming shipping is required.
    - Keeps written_scope_confirmation framed as a separate approval workflow step.
    - Promotes optional profile dimensions when request text or extracted
      requirements genuinely trigger them.
    - Admits grounded custom project-specific dimensions beyond predefined profiles.
    """
    ordered_keys: List[str] = []
    by_key: Dict[str, ApplicableDimension] = {}

    for dim in base_dimensions:
        if dim.key not in by_key:
            ordered_keys.append(dim.key)
            by_key[dim.key] = dim

    assessment_map: Dict[str, object] = {}
    for item in assessments or []:
        raw_key = getattr(item, "key", None)
        if isinstance(raw_key, str) and raw_key.strip():
            key = normalize_dimension_key(raw_key)
            if key:
                assessment_map[key] = item

    req_cats = {normalize_dimension_key(c) for c in raw_requirement_categories if c and c.strip()}
    physical_ecom = _is_physical_ecommerce(request_text, set(ordered_keys))
    digital_only_ecom = bool(_DIGITAL_ONLY_PATTERN.search(request_text))

    # 1. Refine predefined guideline dimensions.
    for key in list(ordered_keys):
        dim = by_key[key]
        spec = DIMENSION_SPECS.get(key)
        assessment = assessment_map.get(key)

        if key == "written_scope_confirmation":
            # Separate approval workflow step — never a technical deliverable or missing technical requirement.
            by_key[key] = dim.model_copy(
                update={
                    "required": True,
                    "reason": "Separate written scope approval workflow step before execution, not a technical deliverable.",
                }
            )
            continue

        if key == "shipping_fulfillment":
            if digital_only_ecom and key not in req_cats:
                by_key[key] = dim.model_copy(
                    update={
                        "required": False,
                        "reason": "Digital-only e-commerce request; physical fulfilment, delivery, and pickup do not apply.",
                    }
                )
                continue
            if physical_ecom or key in req_cats or (spec is not None and _is_triggered_in_text(spec, request_text)):
                ai_reason = (getattr(assessment, "reason", "") or "").strip() if assessment is not None else ""
                note = (
                    ai_reason
                    if ai_reason and not _is_absence_only_reason(ai_reason)
                    else (
                        "Physical-product e-commerce detected; fulfilment method (shipping, local delivery, "
                        "or pickup) requires clarification without assuming shipping is required."
                    )
                )
                by_key[key] = dim.model_copy(update={"required": True, "reason": note})
                continue

        if assessment is not None:
            applicable = bool(getattr(assessment, "applicable", True))
            req_flag = bool(getattr(assessment, "required", dim.required))
            reason_text = (getattr(assessment, "reason", "") or "").strip()
            effective_required = bool(applicable and req_flag)

            if not effective_required:
                # Guard: never treat unstated essential planning decisions as Not Applicable.
                if key in ESSENTIAL_PLANNING_DIMENSIONS:
                    by_key[key] = dim.model_copy(
                        update={
                            "required": True,
                            "reason": (
                                f"{dim.reason} (Kept applicable: absence in client request indicates "
                                "missing information, not irrelevance.)"
                            ),
                        }
                    )
                    continue
                if dim.required and _is_absence_only_reason(reason_text):
                    by_key[key] = dim.model_copy(
                        update={
                            "required": True,
                            "reason": (
                                f"{dim.reason} (Kept applicable: absence of a client statement alone "
                                "does not make this dimension irrelevant.)"
                            ),
                        }
                    )
                    continue

            final_reason = reason_text or dim.reason
            if not applicable and not final_reason:
                final_reason = "Not applicable to this specific client request."
            by_key[key] = dim.model_copy(
                update={
                    "required": effective_required,
                    "reason": final_reason,
                }
            )
            continue

        # No explicit AI assessment: activate optional guideline ONLY if triggered or directly extracted.
        if not dim.required:
            triggered = key in req_cats or (spec is not None and _is_triggered_in_text(spec, request_text))
            if triggered:
                by_key[key] = dim.model_copy(
                    update={
                        "required": True,
                        "reason": f"{dim.reason} (Triggered by this client request.)",
                    }
                )
            elif "not triggered" not in dim.reason.lower():
                by_key[key] = dim.model_copy(
                    update={
                        "reason": f"Optional guideline dimension; not triggered by this client request. {dim.reason}",
                    }
                )

    # 2. Add custom project-specific dimensions proposed by assessments or extracted requirements.
    for key, assessment in assessment_map.items():
        if key in by_key:
            continue
        applicable = bool(getattr(assessment, "applicable", False))
        if not applicable:
            continue
        label = (getattr(assessment, "label", "") or "").strip() or _humanize_dimension_key(key)
        reason = (getattr(assessment, "reason", "") or "").strip() or (
            f"Project-specific dimension identified as applicable for {label}."
        )
        req_flag = bool(getattr(assessment, "required", True))
        ordered_keys.append(key)
        by_key[key] = ApplicableDimension(
            key=key,
            label=label,
            required=req_flag,
            reason=reason,
        )

    for key in req_cats:
        if key in by_key:
            continue
        ordered_keys.append(key)
        by_key[key] = ApplicableDimension(
            key=key,
            label=_humanize_dimension_key(key),
            required=True,
            reason="Custom project-specific dimension extracted directly from the client request.",
        )

    return [by_key[k] for k in ordered_keys]


def find_cross_category_coverage(
    dim_key: str,
    grounded_requirements: Sequence[RequirementItem],
) -> List[RequirementItem]:
    """Return grounded (non-Missing) requirements providing partial evidence for dim_key."""
    patterns = CROSS_CATEGORY_COVERAGE_PATTERNS.get(dim_key)
    if not patterns:
        return []

    matches: List[RequirementItem] = []
    for req in grounded_requirements:
        if req.status == "Missing" or not req.evidence:
            continue
        if req.category == dim_key:
            continue
        # Do not cascade coverage through auto-generated partial-coverage entries.
        if req.description.startswith("Partially covered by "):
            continue
        # Combine exact source quotes (preferred) and description for topic detection.
        source_text = " ".join(ev.quote for ev in req.evidence)
        candidate_text = f"{source_text} {req.description}"
        if any(p.search(source_text) for p in patterns):
            matches.append(req)
        elif dim_key == "scope" and req.category in ("features", "objectives"):
            if any(p.search(candidate_text) for p in patterns):
                matches.append(req)
    return matches


def get_dimension_hint(key: str) -> str:
    """Return the concise AI prompt hint for a dimension key, if configured."""
    return DIMENSION_HINTS.get(key, "")


def list_canonical_project_types() -> List[str]:
    """Return all registered canonical project type labels."""
    return list(PROJECT_PROFILES.keys())


def deduplicate_project_types(names: Iterable[str]) -> List[str]:
    """Normalize and deduplicate project types while keeping fallback only if nothing else matches."""
    specific: List[str] = []
    saw_fallback = False
    for name in names:
        canonical = normalize_project_type(name)
        if canonical == GENERAL_FALLBACK_PROJECT_TYPE:
            saw_fallback = True
        elif canonical not in specific:
            specific.append(canonical)

    if specific:
        return specific
    if saw_fallback or not specific:
        return [GENERAL_FALLBACK_PROJECT_TYPE]
    return [GENERAL_FALLBACK_PROJECT_TYPE]
