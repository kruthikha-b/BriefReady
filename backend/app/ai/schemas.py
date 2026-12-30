"""Internal Pydantic schemas for Gemini structured JSON outputs and AI candidates.

These models intentionally do NOT replace backend/app/schemas.py. They keep the
LLM-facing response schema compact (no character offsets, no verification flags)
so the model cannot fabricate source positions or mark evidence as verified.
"""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas import (
    ApplicableDimension,
    ContradictionItem,
    EvidenceQuote,
    ProjectComponent,
    RequirementItem,
    RequirementStatus,
    SeverityLevel,
)


class CandidateComponent(BaseModel):
    """LLM-predicted project component before deterministic span lookup."""

    name: str = Field(..., min_length=1, description="Canonical project type name.")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Model confidence from 0.0 to 1.0.")
    supporting_quotes: List[str] = Field(
        default_factory=list,
        description="Verbatim phrases from the client request supporting this component.",
    )


class CandidateClassificationOutput(BaseModel):
    """Structured JSON output expected from Gemini during project classification."""

    project_types: List[str] = Field(
        ...,
        min_length=1,
        description="Detected canonical project type label(s). Use fallback if unfamiliar.",
    )
    is_hybrid: bool = Field(
        default=False,
        description="True when the request spans two or more distinct project components.",
    )
    components: List[CandidateComponent] = Field(
        default_factory=list,
        description="Distinct project components detected in the request.",
    )
    classification_rationale: str = Field(
        default="",
        description="Brief explanation grounded strictly in the client request.",
    )


class CandidateRequirement(BaseModel):
    """Single candidate requirement returned by Gemini before EvidenceGuard verification."""

    category: str = Field(..., min_length=1, description="Exact applicable dimension key.")
    description: str = Field(
        ...,
        min_length=1,
        description="Concise statement preserving the original meaning without inventing details.",
    )
    status: RequirementStatus = Field(
        ...,
        description="Confirmed (explicit & clear), Unclear (mentioned but vague/ambiguous/conflicting), or Missing (absent).",
    )
    supporting_quotes: List[str] = Field(
        default_factory=list,
        description="Exact verbatim substrings copied from the client request. Required for Confirmed and Unclear; empty for Missing.",
    )
    component_names: List[str] = Field(
        default_factory=list,
        description="Related project component names when known.",
    )
    ambiguity_reason: Optional[str] = Field(
        default=None,
        description="Why the requirement is vague, conflicting, or insufficiently defined.",
    )
    clarification_needed: Optional[str] = Field(
        default=None,
        description="Brief note describing what must be clarified for Unclear or Missing items.",
    )

    @field_validator("description")
    @classmethod
    def ensure_description_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("description must not be empty or whitespace only")
        return value


class CandidateContradiction(BaseModel):
    """Potential contradiction surfaced by AI for downstream deterministic validation."""

    description: str = Field(..., min_length=1)
    severity: SeverityLevel = "Medium"
    requirement_categories: List[str] = Field(
        default_factory=list,
        description="Dimension keys involved in the potential conflict.",
    )
    supporting_quotes: List[str] = Field(
        default_factory=list,
        description="Verbatim conflicting phrases copied from the client request.",
    )


class CandidateDimensionAssessment(BaseModel):
    """Contextual applicability assessment for a predefined or custom dimension."""

    key: str = Field(..., min_length=1, description="Dimension key (snake_case).")
    label: Optional[str] = Field(default=None, description="Human-readable label for custom dimensions.")
    applicable: bool = Field(
        ...,
        description="True only when this dimension is genuinely relevant to the specific client request.",
    )
    required: bool = Field(
        default=True,
        description="True when unresolved decisions in this dimension should be tracked and scored.",
    )
    reason: str = Field(
        default="",
        description="Brief request-specific rationale explaining why this dimension applies or does not apply.",
    )


class CandidateExtractionOutput(BaseModel):
    """Structured JSON output expected from Gemini during requirement extraction."""

    requirements: List[CandidateRequirement] = Field(default_factory=list)
    potential_contradictions: List[CandidateContradiction] = Field(default_factory=list)
    dimension_assessments: List[CandidateDimensionAssessment] = Field(
        default_factory=list,
        description="Optional contextual applicability assessments for guideline or custom dimensions.",
    )


class UnsupportedCandidateDiagnostic(BaseModel):
    """Records an extraction/evidence failure without misclassifying it as Missing.

    Items here are NEVER promoted to Confirmed scope and NEVER masquerade as
    genuinely absent client decisions.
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


class UnresolvedContradictionCandidate(BaseModel):
    """Potential conflict that could not be linked to >=2 distinct grounded requirements.

    Preserves exact supporting phrases and only genuinely associated requirement IDs
    (0 or 1), without ever padding with unrelated IDs.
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


class CandidateExtractionResult(BaseModel):
    """Typed bundle returned by extract_requirements_bundle for downstream services."""

    requirements: List[RequirementItem] = Field(default_factory=list)
    potential_contradictions: List[ContradictionItem] = Field(default_factory=list)
    unresolved_contradictions: List[UnresolvedContradictionCandidate] = Field(
        default_factory=list,
        description="Conflicts that could not be reliably linked to >=2 distinct grounded requirements.",
    )
    unsupported_candidates: List[UnsupportedCandidateDiagnostic] = Field(
        default_factory=list,
        description="AI candidates rejected or trimmed due to missing/unmatched verbatim quotes (not Missing decisions).",
    )
    effective_dimensions: List[ApplicableDimension] = Field(
        default_factory=list,
        description="Contextually refined guideline and custom dimensions for downstream scoring.",
    )
    model_name: str
    requirement_components: dict[str, List[str]] = Field(
        default_factory=dict,
        description="Optional side-channel mapping requirement ID -> related project component names.",
    )


class CandidateAnalysisResult(BaseModel):
    """Full Stage-1 AI candidate output combining classification and extraction."""

    project_types: List[str]
    is_hybrid: bool
    components: List[ProjectComponent]
    applicable_dimensions: List[ApplicableDimension]
    requirements: List[RequirementItem]
    potential_contradictions: List[ContradictionItem]
    unresolved_contradictions: List[UnresolvedContradictionCandidate] = Field(default_factory=list)
    unsupported_candidates: List[UnsupportedCandidateDiagnostic] = Field(default_factory=list)
    model_name: str
    requirement_components: dict[str, List[str]] = Field(default_factory=dict)
    stage_status: Literal["candidate_unverified"] = "candidate_unverified"
