/**
 * Formatting helpers for copying and exporting the latest edited brief state.
 * Owner: Sulakshana.
 *
 * Always reflects the user's latest edits and preserves manual-edit provenance
 * labels so manually edited text is never presented as source-verified.
 */

export const UNRESOLVED_TEXT = "To be confirmed";

export const BRIEF_SECTION_ORDER = [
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
];

export const BRIEF_SECTION_LABELS = {
  objectives: "Objectives",
  scope: "Scope",
  features: "Features",
  constraints: "Constraints",
  budget: "Budget",
  timeline: "Timeline",
  responsibilities: "Responsibilities",
  dependencies: "Dependencies",
  acceptance_criteria: "Acceptance Criteria",
  exclusions: "Exclusions",
  revision_limits: "Revision Limits",
  written_scope_confirmation: "Written Scope Confirmation",
};

export function getSectionLabel(sectionKey) {
  return (
    BRIEF_SECTION_LABELS[sectionKey] ||
    String(sectionKey || "")
      .replace(/_/g, " ")
      .replace(/\b\w/g, (ch) => ch.toUpperCase())
  );
}

export function isManuallyEdited(item) {
  return item?.edit_provenance?.source === "manual_edit";
}

export function formatBriefSectionText(sectionKey, section, options = {}) {
  const { includeHeader = true, includeStatus = true, includeProvenance = true } = options;
  const label = getSectionLabel(sectionKey);
  const status = section?.status || UNRESOLVED_TEXT;
  const value = status === UNRESOLVED_TEXT ? UNRESOLVED_TEXT : section?.value || UNRESOLVED_TEXT;
  const manualTag = includeProvenance && isManuallyEdited(section) ? " [Manually edited]" : "";

  if (!includeHeader) {
    return `${value}${manualTag}`;
  }

  const statusPart = includeStatus ? ` (${status})` : "";
  const reqRefs =
    includeProvenance && Array.isArray(section?.requirement_ids) && section.requirement_ids.length > 0
      ? `\nRequirement Refs: ${section.requirement_ids.join(", ")}`
      : "";

  return `${label}${statusPart}${manualTag}\n${value}${reqRefs}`;
}

export function formatQuestionText(question, index = null, options = {}) {
  const { includeReason = true, includeStatus = false } = options;
  if (!question) return "";
  const prefix = question.id || (index !== null ? `Q-${String(index + 1).padStart(3, "0")}` : "Q");
  const priority = question.priority ? `[${question.priority}] ` : "";
  const statusTag = includeStatus && question.status ? ` (${question.status})` : "";
  const manualTag = isManuallyEdited(question) ? " [Manually edited]" : "";
  const refs =
    Array.isArray(question.requirement_ids) && question.requirement_ids.length > 0
      ? ` (Refs: ${question.requirement_ids.join(", ")})`
      : "";
  const lines = [`${prefix} ${priority}${question.question}${statusTag}${manualTag}`];
  if (includeReason && question.reason) {
    lines.push(`Why this matters: ${question.reason}${refs}`);
  } else if (refs) {
    lines.push(refs.trim());
  }
  return lines.join("\n");
}

export function formatQuestionsListText(questions = [], options = {}) {
  if (!Array.isArray(questions) || questions.length === 0) {
    return "Clarification Questions\nNone currently open.";
  }
  const body = questions.map((q, idx) => formatQuestionText(q, idx, options)).join("\n\n");
  return `Clarification Questions (${questions.length})\n\n${body}`;
}

export function formatDeliverablesChecklistText(deliverables = []) {
  if (!Array.isArray(deliverables) || deliverables.length === 0) {
    return "Confirmed Deliverables Checklist\n- To be confirmed (no verified confirmed deliverables yet)";
  }
  const lines = deliverables.map((item) => {
    const mark = item.checked ? "[x]" : "[ ]";
    const manualTag = isManuallyEdited(item) ? " [Manually edited]" : "";
    const refs =
      Array.isArray(item.requirement_ids) && item.requirement_ids.length > 0
        ? ` (${item.requirement_ids.join(", ")})`
        : "";
    return `- ${mark} ${item.title}${manualTag}${refs}: ${item.description}`;
  });
  return `Confirmed Deliverables Checklist\n${lines.join("\n")}`;
}

export function formatPendingDecisionsText(pendingDecisions = []) {
  if (!Array.isArray(pendingDecisions) || pendingDecisions.length === 0) {
    return "Pending Decisions\n- None";
  }
  const lines = pendingDecisions.map((item) => {
    const qRef = item.question_id ? ` [Question: ${item.question_id}]` : "";
    const reqRefs =
      Array.isArray(item.requirement_ids) && item.requirement_ids.length > 0
        ? ` (${item.requirement_ids.join(", ")})`
        : "";
    return `- [${item.status}] ${item.title}${reqRefs}${qRef}: ${item.reason}`;
  });
  return `Pending Decisions\n${lines.join("\n")}`;
}

/**
 * Dynamically synthesize a client-ready written scope confirmation text from
 * the current edited analysis state.
 */
export function buildWrittenScopeConfirmationDraft(analysis) {
  if (!analysis) return UNRESOLVED_TEXT;

  const brief = analysis.structured_brief || {};
  const deliverables = Array.isArray(analysis.confirmed_deliverables)
    ? analysis.confirmed_deliverables
    : [];
  const pending = Array.isArray(analysis.pending_decisions)
    ? analysis.pending_decisions
    : [];
  const projectTypes = Array.isArray(analysis.project_types)
    ? analysis.project_types
    : [];

  const hasManual =
    Boolean(analysis?.provenance?.manual_edits_present) ||
    Object.values(brief).some((s) => isManuallyEdited(s)) ||
    deliverables.some((d) => isManuallyEdited(d));

  const lines = ["DRAFT WRITTEN SCOPE CONFIRMATION (For Client Reply / Email)"];
  if (projectTypes.length > 0) {
    lines.push(`Project Type(s): ${projectTypes.join(", ")}`);
  }
  if (hasManual) {
    lines.push(
      "Note: Contains manual edits made after initial extraction. Please review all items carefully before confirming."
    );
  }

  lines.push("");
  lines.push("Confirmed Deliverables:");
  if (deliverables.length > 0) {
    for (const item of deliverables) {
      const manualTag = isManuallyEdited(item) ? " [Manually edited]" : "";
      const refs =
        Array.isArray(item.requirement_ids) && item.requirement_ids.length > 0
          ? ` (${item.requirement_ids.join(", ")})`
          : "";
      lines.push(`- ${item.title}${manualTag}${refs}: ${item.description}`);
    }
  } else {
    lines.push(`- ${UNRESOLVED_TEXT}`);
  }

  lines.push("");
  lines.push("Key Terms & Boundaries:");
  for (const key of [
    "timeline",
    "budget",
    "acceptance_criteria",
    "dependencies",
    "responsibilities",
    "exclusions",
    "revision_limits",
  ]) {
    const sec = brief[key];
    const label = getSectionLabel(key);
    const manualTag = isManuallyEdited(sec) ? " [Manually edited]" : "";
    if (!sec || sec.status === UNRESOLVED_TEXT) {
      lines.push(`- ${label}: ${UNRESOLVED_TEXT}`);
    } else {
      lines.push(`- ${label} (${sec.status})${manualTag}: ${sec.value}`);
    }
  }

  if (pending.length > 0) {
    lines.push("");
    lines.push("Pending Decisions Before Kickoff:");
    for (const item of pending) {
      const qRef = item.question_id ? ` [Ref: ${item.question_id}]` : "";
      lines.push(`- ${item.title}${qRef}: ${item.reason}`);
    }
  }

  lines.push("");
  lines.push(
    "To confirm scope, please reply in writing confirming the deliverables above, resolving each pending decision, and naming the authorized approver."
  );

  return lines.join("\n");
}

export function formatScopeConfirmationText(analysis) {
  const section = analysis?.structured_brief?.written_scope_confirmation;
  if (section && section.status !== UNRESOLVED_TEXT && section.value && section.value !== UNRESOLVED_TEXT) {
    const manualTag = isManuallyEdited(section) ? "\n[Note: Written scope confirmation was manually edited.]" : "";
    return `${section.value}${manualTag}`;
  }
  return buildWrittenScopeConfirmationDraft(analysis);
}

/**
 * Format the entire reviewed brief reflecting the user's latest edits.
 */
export function formatCompleteBriefText(analysis) {
  if (!analysis) return "";

  const lines = ["BRIEFREADY — PROJECT BRIEF"];
  if (Array.isArray(analysis.project_types) && analysis.project_types.length > 0) {
    lines.push(`Project Type(s): ${analysis.project_types.join(", ")}`);
  }
  if (analysis.readiness) {
    lines.push(
      `Requirement Completeness: ${analysis.readiness.score}/100 (${analysis.readiness.level})`
    );
  }
  if (analysis?.provenance?.manual_edits_present) {
    const count = analysis.provenance.edit_history?.length || 0;
    lines.push(
      `Provenance Notice: Includes ${count || "manual"} manual edit(s). Manually edited items are labeled [Manually edited] and are separate from source-verified client statements.`
    );
  }

  lines.push("");
  lines.push("=".repeat(48));
  lines.push("STRUCTURED PROJECT BRIEF");
  lines.push("=".repeat(48));

  const brief = analysis.structured_brief || {};
  for (const key of BRIEF_SECTION_ORDER) {
    if (key === "written_scope_confirmation") continue;
    lines.push("");
    lines.push(formatBriefSectionText(key, brief[key]));
  }

  lines.push("");
  lines.push("=".repeat(48));
  lines.push(formatDeliverablesChecklistText(analysis.confirmed_deliverables));

  lines.push("");
  lines.push("=".repeat(48));
  lines.push(formatPendingDecisionsText(analysis.pending_decisions));

  lines.push("");
  lines.push("=".repeat(48));
  lines.push(
    formatQuestionsListText(analysis.prioritised_questions, {
      includeReason: true,
      includeStatus: true,
    })
  );

  lines.push("");
  lines.push("=".repeat(48));
  lines.push("WRITTEN SCOPE CONFIRMATION");
  lines.push("=".repeat(48));
  lines.push(formatScopeConfirmationText(analysis));

  const history = analysis?.provenance?.edit_history || [];
  if (history.length > 0) {
    lines.push("");
    lines.push("=".repeat(48));
    lines.push(`MANUAL EDIT PROVENANCE (${history.length})`);
    for (const entry of history) {
      lines.push(
        `- ${entry.edit_id} | ${entry.target_path} | by ${entry.edited_by} at ${entry.edited_at}`
      );
    }
  }

  return lines.join("\n");
}
