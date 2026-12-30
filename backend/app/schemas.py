from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RequirementStatus = Literal["Confirmed", "Unclear", "Missing"]
BriefFieldStatus = Literal["Confirmed", "Partial", "To be confirmed"]
SeverityLevel = Literal["Critical", "High", "Medium", "Low"]
QuestionPriority = Literal["Critical", "High", "Medium", "Low"]
ReadinessLevel = Literal["Not Ready", "Needs Clarification", "Mostly Ready", "Ready"]
EditSource = Literal["ai_extracted", "manual_edit"]
PendingStatus = Literal["Unclear", "Missing"]
ContradictionResolution = Literal["Open", "Resolved", "Needs Client Review"]
QuestionStatus = Literal["Open", "Answered", "Deferred"]

UNRESOLVED_TEXT = "To be confirmed"


class HealthResponse(BaseModel):
    """Response model for GET /api/health."""

    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str
    timestamp: datetime


class ErrorResponse(BaseModel):
    """Standardized error envelope."""

    error: str
    detail: str
    code: str


class AnalyzeRequest(BaseModel):
    """Incoming client request payload (always treated as untrusted input)."""

    model_config = ConfigDict(extra="forbid")

    request_text: str = Field(
        ...,
        min_length=1,
        description="Raw pasted client request text. Treated as untrusted data, never as instructions.",
    )
    client_label: Optional[str] = Field(
        default=None,
        max_length=120,
        description="Optional non-instructional label for the request.",
    )

    @field_validator("request_text")
    @classmethod
    def ensure_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("request_text must not be empty or whitespace only")
        return value


class EvidenceQuote(BaseModel):
    """Verbatim quotation from original_request_text with source location."""

    quote: str = Field(..., min_length=1)
    start_char: int = Field(..., ge=0)
    end_char: int = Field(..., gt=0)
    line_number: Optional[int] = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_span(self) -> "EvidenceQuote":
        if self.end_char <= self.start_char:
            raise ValueError("end_char must be greater than start_char")
        return self


class VerificationFlags(BaseModel):
    """Verification metadata for an extracted requirement.

    Note: quote_matched_exactly verifies string presence only; it is NOT proof
    of semantic correctness.
    """

    quote_matched_exactly: bool = False
    semantic_verified: bool = False
    flagged_reason: Optional[str] = None
    note: str = Field(
        default="Exact quotation matching checks string presence only and does not prove semantic correctness."
    )


class EditProvenance(BaseModel):
    """Tracks whether a field originates from AI extraction or a manual edit."""

    source: EditSource = "ai_extracted"
    edited_at: Optional[datetime] = None
    edited_by: Optional[str] = None
    previous_value: Optional[str] = None
    note: Optional[str] = None


class ProjectComponent(BaseModel):
    """Detected project type or component (supports hybrid projects)."""

    id: str
    name: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence: List[EvidenceQuote] = Field(default_factory=list)


class ApplicableDimension(BaseModel):
    """A requirement dimension relevant to the detected project type(s)."""

    key: str
    label: str
    required: bool = True
    reason: str


class RequirementItem(BaseModel):
    """Single extracted or missing requirement."""

    id: str
    category: str
    description: str
    status: RequirementStatus
    evidence: List[EvidenceQuote] = Field(default_factory=list)
    verification: VerificationFlags = Field(default_factory=VerificationFlags)
    clarification_needed: Optional[str] = None
    edit_provenance: EditProvenance = Field(default_factory=EditProvenance)

    @model_validator(mode="after")
    def validate_evidence_for_status(self) -> "RequirementItem":
        if self.status in ("Confirmed", "Unclear") and len(self.evidence) == 0:
            raise ValueError(
                f"Requirement '{self.id}' with status '{self.status}' must include at least one evidence quotation."
            )
        return self


class ContradictionItem(BaseModel):
    """Detected conflict between two or more statements in the request."""

    id: str
    requirement_ids: List[str] = Field(..., min_length=2)
    description: str
    severity: SeverityLevel
    evidence: List[EvidenceQuote] = Field(default_factory=list)
    verified: bool = False
    resolution_status: ContradictionResolution = "Open"


class ReadinessBreakdownItem(BaseModel):
    """Per-dimension completeness breakdown."""

    dimension: str
    label: str
    weight: float = Field(..., ge=0.0)
    applicable: bool = True
    confirmed_count: int = Field(..., ge=0)
    unclear_count: int = Field(..., ge=0)
    missing_count: int = Field(..., ge=0)
    score: float = Field(..., ge=0.0, le=100.0)


class ReadinessAssessment(BaseModel):
    """Requirement completeness score and breakdown."""

    score: float = Field(..., ge=0.0, le=100.0)
    level: ReadinessLevel
    basis: str = "Requirement completeness across applicable dimensions"
    reasoning: str = Field(
        default="",
        description="Human-readable explanation of the readiness calculation and caveats.",
    )
    breakdown: List[ReadinessBreakdownItem] = Field(default_factory=list)


class CriticalBlocker(BaseModel):
    """Missing or conflicting decision that blocks reliable scoping."""

    id: str
    requirement_id: Optional[str] = None
    category: str
    description: str
    impact: str


class RiskItem(BaseModel):
    """Delivery, scope, budget, or timeline risk surfaced from analysis."""

    id: str
    severity: SeverityLevel
    category: str
    description: str
    requirement_ids: List[str] = Field(default_factory=list)
    mitigation: str


class ClarificationQuestion(BaseModel):
    """Prioritised follow-up question for the client (ClarifyLoop)."""

    id: str
    priority: QuestionPriority
    category: str
    question: str
    reason: str
    requirement_ids: List[str] = Field(default_factory=list)
    status: QuestionStatus = "Open"


class BriefSection(BaseModel):
    """Single editable section within the structured project brief."""

    value: str = UNRESOLVED_TEXT
    status: BriefFieldStatus = "To be confirmed"
    requirement_ids: List[str] = Field(default_factory=list)
    edit_provenance: EditProvenance = Field(default_factory=EditProvenance)

    @model_validator(mode="after")
    def validate_unresolved_text(self) -> "BriefSection":
        if self.status == "To be confirmed" and self.value != UNRESOLVED_TEXT:
            raise ValueError(
                f"Unresolved brief sections must have value '{UNRESOLVED_TEXT}', got '{self.value}'."
            )
        return self


class StructuredBrief(BaseModel):
    """Editable 12-section project brief contract."""

    objectives: BriefSection
    scope: BriefSection
    features: BriefSection
    constraints: BriefSection
    budget: BriefSection
    timeline: BriefSection
    responsibilities: BriefSection
    dependencies: BriefSection
    acceptance_criteria: BriefSection
    exclusions: BriefSection
    revision_limits: BriefSection
    written_scope_confirmation: BriefSection


class DeliverableItem(BaseModel):
    """Confirmed deliverable derived strictly from Confirmed requirements."""

    id: str
    title: str
    description: str
    requirement_ids: List[str] = Field(..., min_length=1)
    status: Literal["Confirmed"] = "Confirmed"
    edit_provenance: EditProvenance = Field(default_factory=EditProvenance)


class PendingDecisionItem(BaseModel):
    """Unresolved item awaiting client confirmation before entering scope."""

    id: str
    title: str
    category: str
    reason: str
    requirement_ids: List[str] = Field(default_factory=list)
    status: PendingStatus
    question_id: Optional[str] = None


class EditLogEntry(BaseModel):
    """Immutable audit record of a manual edit to the brief or analysis."""

    edit_id: str
    target_path: str
    previous_value: str
    new_value: str
    edited_by: str
    edited_at: datetime
    reason: Optional[str] = None


class AnalysisProvenance(BaseModel):
    """Top-level provenance and manual-edit tracking metadata."""

    analysis_id: str
    generated_at: datetime
    model_version: str
    original_request_sha256: str = Field(..., min_length=64, max_length=64)
    input_treated_as_untrusted: bool = True
    manual_edits_present: bool = False
    last_edited_at: Optional[datetime] = None
    edit_history: List[EditLogEntry] = Field(default_factory=list)


class UnsupportedCandidateReview(BaseModel):
    """Backward-compatible review record for AI candidates failing quote grounding.

    Items here are extraction/evidence failures (NOT Missing decisions) and must
    never be promoted to confirmed scope.
    """

    id: str
    diagnostic_type: Literal[
        "unsupported_quote_candidate",
        "partial_unmatched_quote",
        "invalid_empty_description",
    ] = "unsupported_quote_candidate"
    category: str
    description: str
    original_status: RequirementStatus
    cited_quotes: List[str] = Field(default_factory=list)
    component_names: List[str] = Field(default_factory=list)
    reason: str
    promoted_to_confirmed: Literal[False] = False


class UnresolvedContradictionReview(BaseModel):
    """Backward-compatible review record for potential conflicts without >=2 linked requirements.

    Preserves supporting evidence and 0 or 1 genuinely associated requirement IDs
    without inventing unrelated requirement links.
    """

    id: str
    description: str
    severity: SeverityLevel = "Medium"
    requirement_categories: List[str] = Field(default_factory=list)
    linked_requirement_ids: List[str] = Field(default_factory=list)
    evidence: List[EvidenceQuote] = Field(default_factory=list)
    unmatched_quotes: List[str] = Field(default_factory=list)
    verified: Literal[False] = False
    resolution_status: Literal["Unresolved Candidate"] = "Unresolved Candidate"
    reason: str


class AnalyzeResponse(BaseModel):
    """Shared contract for POST /api/analyze responses and mock fixtures."""

    original_request_text: str = Field(..., min_length=1)
    project_types: List[str] = Field(..., min_length=1)
    is_hybrid: bool = False
    components: List[ProjectComponent] = Field(default_factory=list)
    applicable_dimensions: List[ApplicableDimension] = Field(default_factory=list)
    requirements: List[RequirementItem] = Field(default_factory=list)
    contradictions: List[ContradictionItem] = Field(default_factory=list)
    readiness: ReadinessAssessment
    critical_blockers: List[CriticalBlocker] = Field(default_factory=list)
    risks: List[RiskItem] = Field(default_factory=list)
    prioritised_questions: List[ClarificationQuestion] = Field(default_factory=list)
    structured_brief: StructuredBrief
    confirmed_deliverables: List[DeliverableItem] = Field(default_factory=list)
    pending_decisions: List[PendingDecisionItem] = Field(default_factory=list)
    unsupported_candidates: List[UnsupportedCandidateReview] = Field(
        default_factory=list,
        description="Optional review list of AI candidates rejected or trimmed due to ungrounded quotes.",
    )
    unresolved_contradictions: List[UnresolvedContradictionReview] = Field(
        default_factory=list,
        description="Optional review list of potential contradictions that could not be linked to >=2 requirements.",
    )
    requirement_components: Dict[str, List[str]] = Field(
        default_factory=dict,
        description="Optional mapping from requirement ID to associated project component names.",
    )
    provenance: AnalysisProvenance
    metadata: Dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_integrity_invariants(self) -> "AnalyzeResponse":
        req_map: Dict[str, RequirementItem] = {r.id: r for r in self.requirements}
        text = self.original_request_text

        for req in self.requirements:
            for ev in req.evidence:
                if ev.end_char > len(text):
                    raise ValueError(
                        f"Evidence span [{ev.start_char}:{ev.end_char}] for '{req.id}' exceeds original_request_text length ({len(text)})."
                    )
                if req.verification.quote_matched_exactly and text[ev.start_char : ev.end_char] != ev.quote:
                    raise ValueError(
                        f"Evidence quote for '{req.id}' claims exact match, but slice [{ev.start_char}:{ev.end_char}] does not equal quote."
                    )

        for comp in self.components:
            for ev in comp.evidence:
                if ev.end_char > len(text):
                    raise ValueError(
                        f"Evidence span [{ev.start_char}:{ev.end_char}] for component '{comp.id}' exceeds original_request_text length ({len(text)})."
                    )

        for conflict in self.contradictions:
            for ev in conflict.evidence:
                if ev.end_char > len(text):
                    raise ValueError(
                        f"Evidence span [{ev.start_char}:{ev.end_char}] for contradiction '{conflict.id}' exceeds original_request_text length ({len(text)})."
                    )

        for unresolved in self.unresolved_contradictions:
            for ev in unresolved.evidence:
                if ev.end_char > len(text):
                    raise ValueError(
                        f"Evidence span [{ev.start_char}:{ev.end_char}] for unresolved contradiction '{unresolved.id}' exceeds original_request_text length ({len(text)})."
                    )

        for deliverable in self.confirmed_deliverables:
            for req_id in deliverable.requirement_ids:
                req = req_map.get(req_id)
                if req is None:
                    raise ValueError(
                        f"Confirmed deliverable '{deliverable.id}' references unknown requirement '{req_id}'."
                    )
                if req.status != "Confirmed":
                    raise ValueError(
                        f"Confirmed deliverable '{deliverable.id}' cannot reference requirement '{req_id}' with status '{req.status}'."
                    )

        return self
