"""Extensible adaptive project-type and requirement-dimension configuration.

Supports single and hybrid projects without duplicating common or shared dimensions.
Adding a new project type requires only adding an entry to PROJECT_PROFILES (or
calling register_project_profile).
"""

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from app.schemas import ApplicableDimension

GENERAL_FALLBACK_PROJECT_TYPE = "General Software / Digital Project"


@dataclass(frozen=True)
class DimensionSpec:
    """Internal dimension definition including a concise extraction hint for the AI prompt."""

    key: str
    label: str
    reason: str
    required: bool = True
    prompt_hint: str = ""

    def to_applicable_dimension(self, reason_override: Optional[str] = None) -> ApplicableDimension:
        return ApplicableDimension(
            key=self.key,
            label=self.label,
            required=self.required,
            reason=reason_override or self.reason,
        )


@dataclass(frozen=True)
class ProjectProfile:
    """Defines a canonical project type, matching aliases, and project-specific dimensions."""

    name: str
    aliases: Tuple[str, ...]
    specific_dimensions: Tuple[DimensionSpec, ...]


# Core brief dimensions shared by every project (aligned with docs/api-contract.md).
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
        prompt_hint="High-level scope boundaries and what is explicitly included.",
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
        prompt_hint="Explicit budget, cap, range, currency, or fee exclusions.",
    ),
    DimensionSpec(
        key="timeline",
        label="Timeline & Deadlines",
        reason="Target launch dates, milestones, and schedule constraints.",
        prompt_hint="Deadlines, target launch dates, milestones, or urgent timing terms (e.g. ASAP).",
    ),
    DimensionSpec(
        key="responsibilities",
        label="Roles & Responsibilities",
        reason="Clarifies client vs. delivery-team ownership across workstreams.",
        prompt_hint="Who owns development, copy, QA, setup, maintenance, and approvals.",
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
        reason="Identifies formal approval responsibilities and sign-off before execution.",
        prompt_hint="Sign-off process, authorized approver, or written confirmation requirement.",
    ),
)

_CONTENT_ASSETS_DIM = DimensionSpec(
    key="content_assets",
    label="Content & Asset Ownership",
    reason="Clarifies ownership and delivery schedule for copy, media, and brand assets.",
    prompt_hint="Who supplies and owns text copy, photos, videos, logos, and icons.",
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
                reason="Websites need explicit SEO and accessibility target standards.",
                prompt_hint="Explicit SEO deliverables (meta tags, sitemap) or accessibility standard (e.g. WCAG).",
            ),
            DimensionSpec(
                key="hosting_deployment",
                label="Hosting, Domain & Deployment",
                reason="Clarifies domain DNS, hosting provider, SSL, and CMS ownership.",
                prompt_hint="Who owns domain, hosting, DNS, CMS editing, and launch deployment.",
            ),
            DimensionSpec(
                key="responsive_browsers",
                label="Responsive & Browser Support",
                reason="Defines supported devices, breakpoints, and browser targets.",
                prompt_hint="Desktop/tablet/mobile support and required browser compatibility.",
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
                prompt_hint="Payment provider, currencies, taxes, discounts, receipts, and refund rules.",
            ),
            DimensionSpec(
                key="catalog_inventory",
                label="Product Catalog & Inventory",
                reason="Defines SKU count, variants, inventory tracking, and data import source.",
                prompt_hint="Number of products, variants, stock tracking, and catalog migration source.",
            ),
            DimensionSpec(
                key="shipping_fulfillment",
                label="Shipping & Fulfillment",
                reason="Clarifies delivery zones, carrier rates, pickup, and order tracking.",
                prompt_hint="Shipping regions, rate calculation, fulfillment workflow, and returns policy.",
            ),
            DimensionSpec(
                key="legal_compliance",
                label="Legal & Privacy Compliance",
                reason="Online stores handle customer payments and personal data requiring stated policies.",
                prompt_hint="Terms, privacy policy, cookie consent, PCI/GDPR or regional requirements.",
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
                prompt_hint="iOS, Android, cross-platform vs native, tablet support, and min OS versions.",
            ),
            DimensionSpec(
                key="offline_push_capabilities",
                label="Offline Mode & Push Notifications",
                reason="Mobile UX depends on explicit offline sync and notification decisions.",
                prompt_hint="Offline caching/sync, push notifications, deep links, or background tasks.",
            ),
            DimensionSpec(
                key="app_store_submission",
                label="App Store Submission & Ownership",
                reason="Clarifies developer accounts, store review, and release responsibilities.",
                prompt_hint="Apple/Google developer account ownership, store assets, and review handling.",
            ),
            DimensionSpec(
                key="device_permissions",
                label="Device Hardware & Permissions",
                reason="Identifies camera, GPS, biometrics, or Bluetooth integrations and permissions.",
                prompt_hint="Explicit hardware APIs, permissions, or sensor dependencies.",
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
                reason="Custom software needs explicit external APIs, webhooks, and system boundaries.",
                prompt_hint="Required third-party APIs, legacy systems, SSO, webhooks, or tech constraints.",
            ),
            DimensionSpec(
                key="auth_security",
                label="Authentication & Security",
                reason="Defines login flows, user roles, encryption, and compliance targets.",
                prompt_hint="Auth method, MFA, user roles, permissions, audit logging, or security requirements.",
            ),
            DimensionSpec(
                key="data_model_migration",
                label="Data Ownership & Migration",
                reason="Clarifies existing data sources, retention, backups, and migration scope.",
                prompt_hint="Legacy data import/migration, retention policy, backups, and data ownership.",
            ),
            DimensionSpec(
                key="deployment_environments",
                label="Environments & Operations",
                reason="Defines hosting, staging/production environments, monitoring, and handoff.",
                prompt_hint="Cloud/on-prem hosting, CI/CD, staging vs prod, SLA, and post-launch support.",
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
                prompt_hint="Input databases/APIs/CSVs, real-time vs scheduled refresh, and data ownership.",
            ),
            DimensionSpec(
                key="metrics_kpis",
                label="Metrics, KPIs & Definitions",
                reason="Prevents ambiguity over metric formulas, date ranges, and aggregations.",
                prompt_hint="Exact KPIs, formulas, filters, time zones, and visualization types.",
            ),
            DimensionSpec(
                key="role_based_access",
                label="User Roles & Data Access",
                reason="Internal/analytics views require clear access permissions per role.",
                prompt_hint="Who can view, edit, filter, or manage records and admin permissions.",
            ),
            DimensionSpec(
                key="export_reporting",
                label="Exports & Scheduled Reports",
                reason="Clarifies CSV/PDF export, drill-downs, or automated alert expectations.",
                prompt_hint="Explicit CSV/PDF export, scheduled emails, alerts, or audit trail needs.",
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
                prompt_hint="Wireframes, high-fidelity screens, design tokens/system, source files, and handoff.",
            ),
            DimensionSpec(
                key="user_research_testing",
                label="User Research & Usability Testing",
                reason="Defines whether discovery interviews, personas, or usability tests are in scope.",
                prompt_hint="Explicit research, user interviews, A/B or usability testing expectations.",
            ),
            DimensionSpec(
                key="brand_guidelines",
                label="Brand Guidelines & Visual Direction",
                reason="Identifies existing brand kits, typography, color palettes, and references.",
                prompt_hint="Existing brand assets, style guides, or concrete visual references.",
            ),
            DimensionSpec(
                key="prototype_interactivity",
                label="Prototype Scope & Fidelity",
                reason="Clarifies clickable prototype depth, animations, and responsive variants.",
                prompt_hint="Interactive prototype flows, motion specs, light/dark modes, or breakpoints.",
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
                prompt_hint="Expected output formats, documentation, source ownership, and handover method.",
            ),
            DimensionSpec(
                key="target_users_context",
                label="Target Users & Operating Context",
                reason="Clarifies who uses the output and in what environment.",
                prompt_hint="Intended users, scale, platform, and operating environment.",
            ),
            DimensionSpec(
                key="approval_workflow",
                label="Approval Workflow & Stakeholders",
                reason="Identifies decision-makers and review milestones.",
                prompt_hint="Key stakeholders, review checkpoints, and final approval owner.",
            ),
        ),
    ),
}

# Lookup map for O(1) dimension prompt hints keyed by dimension key.
DIMENSION_HINTS: Dict[str, str] = {}
for _spec in COMMON_DIMENSIONS:
    DIMENSION_HINTS[_spec.key] = _spec.prompt_hint
for _profile in PROJECT_PROFILES.values():
    for _spec in _profile.specific_dimensions:
        DIMENSION_HINTS.setdefault(_spec.key, _spec.prompt_hint)


def register_project_profile(profile: ProjectProfile) -> None:
    """Register or override a project profile to extend adaptive classification."""
    PROJECT_PROFILES[profile.name] = profile
    for spec in profile.specific_dimensions:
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

    # Prefer more specific alias matches (longest alias first).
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
    """Assemble common + project-specific dimensions with deduplication for hybrid projects."""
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
            reason = f"{spec.reason} (Applicable to: {', '.join(sources)})"
        else:
            reason = spec.reason
        result.append(spec.to_applicable_dimension(reason_override=reason))

    return result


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
