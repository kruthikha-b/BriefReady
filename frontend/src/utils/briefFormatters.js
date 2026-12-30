/**
 * Plain-language formatting helpers for copying, displaying, and exporting
 * BriefReady project briefs (Owner: Sulakshana / refined for client readiness).
 *
 * Client-facing helpers strip internal IDs, offsets, hashes, and technical
 * jargon while preserving partial estimates and manual-edit transparency.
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
  objectives: "Project overview",
  scope: "Scope",
  features: "Features",
  constraints: "Design & technical expectations",
  budget: "Budget",
  timeline: "Timeline",
  responsibilities: "Responsibilities",
  dependencies: "Dependencies",
  acceptance_criteria: "Acceptance criteria",
  exclusions: "Out of scope",
  revision_limits: "Included revisions",
  written_scope_confirmation: "Client confirmation",
  // Project-specific friendly labels
  payment_tax_checkout: "Payments & checkout",
  catalog_inventory: "Catalog & inventory",
  shipping_fulfillment: "Fulfilment, delivery & pickup",
  legal_compliance: "Legal & privacy",
  content_assets: "Content & assets",
  seo_accessibility: "SEO & accessibility",
  hosting_deployment: "Hosting & deployment",
  responsive_browsers: "Device & browser support",
  target_platforms_os: "Target platforms",
  offline_push_capabilities: "Offline & notifications",
  app_store_submission: "App store publishing",
  device_permissions: "Device permissions",
  architecture_integrations: "Integrations",
  auth_security: "Sign-in & security",
  data_model_migration: "Data & migration",
  deployment_environments: "Hosting & environments",
  data_sources_pipelines: "Data sources",
  metrics_kpis: "Dashboard metrics",
  role_based_access: "User roles & access",
  export_reporting: "Exports & reports",
  design_deliverables_handoff: "Design deliverables",
  user_research_testing: "User research",
  brand_guidelines: "Brand guidelines",
  prototype_interactivity: "Prototype scope",
  deliverable_format: "Deliverable format",
  target_users_context: "Target users",
  approval_workflow: "Approval workflow",
  contradiction: "Conflicting statements",
};

const INTERNAL_ID_PATTERN =
  /\s*[\[(]?\b(?:REQ|CON-U|CON|UCON|BLK|DIAG|DEL|PND|RSK|COMP|EDIT|Q)-?\d+\b[\])]?/g;

export function getSectionLabel(sectionKey) {
  if (!sectionKey) return "General";
  if (BRIEF_SECTION_LABELS[sectionKey]) return BRIEF_SECTION_LABELS[sectionKey];
  return String(sectionKey)
    .replace(/_/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function isManuallyEdited(item) {
  return item?.edit_provenance?.source === "manual_edit";
}

/**
 * Strip internal identifiers and technical artifacts from client-facing strings.
 */
export function stripInternalIds(text) {
  if (!text) return "";
  return String(text)
    .replace(INTERNAL_ID_PATTERN, "")
    .replace(/\(\s*[,;:\s]*\)/g, "")
    .replace(/\[\s*[,;:\s]*\]/g, "")
    .replace(/\bRef:\s*/gi, "")
    .replace(/\s+(?:on|for)\s*([.,;:!?])/gi, "$1")
    .replace(/\s{2,}/g, " ")
    .replace(/\s+([.,;:!?])/g, "$1")
    .trim();
}

/**
 * Clean machine-style reasons into short client-readable explanations.
 */
export function cleanClientReason(reason, fallback = "") {
  const cleaned = stripInternalIds(reason || fallback)
    .replace(/Dimension absent from client request\.?/gi, "")
    .replace(/Exact quotation matching checks string presence only[^.]*\.?/gi, "")
    .replace(/Candidate AI extraction awaiting EvidenceGuard verification\.?/gi, "")
    .replace(/Cross-category partial coverage from [^;]+;\s*/gi, "")
    .replace(/Client-stated context \(not confirmed\):\s*/gi, "Mentioned in request: ")
    .replace(/Resolves conflict\s+impacting/gi, "Resolves conflicting expectations affecting")
    .replace(/Clarifies potential conflict\s+impacting/gi, "Clarifies expectations affecting")
    .replace(/Unblocks\s*:\s*/gi, "")
    .replace(/\s{2,}/g, " ")
    .trim();
  return cleaned || fallback;
}

export function deriveProjectTitle(analysis, clientLabel = "") {
  const trimmedLabel = String(clientLabel || analysis?.metadata?.client_label || "").trim();
  if (trimmedLabel) return trimmedLabel;
  const types = Array.isArray(analysis?.project_types) ? analysis.project_types : [];
  if (types.length > 0) {
    return types.length === 1 ? `${types[0]} Project Brief` : `${types.slice(0, 2).join(" & ")} Brief`;
  }
  return "Project Brief";
}

/**
 * Preserve client-stated approximate or conditional context (such as rough
 * budget or flexible timeline) without converting estimates into fixed commitments.
 */
export function getPartialContextForSection(sectionKey, analysis) {
  const reqs = Array.isArray(analysis?.requirements) ? analysis.requirements : [];
  const section = analysis?.structured_brief?.[sectionKey];

  // If the section already holds confirmed or manually edited content, use it directly.
  if (section && section.status !== UNRESOLVED_TEXT && section.value && section.value !== UNRESOLVED_TEXT) {
    return {
      hasPartial: false,
      summary: section.value,
      status: section.status,
      quotes: [],
    };
  }

  const related = reqs.filter((r) => {
    if (r.category !== sectionKey) return false;
    return r.status === "Unclear" && Array.isArray(r.evidence) && r.evidence.length > 0;
  });

  if (related.length === 0) {
    return { hasPartial: false, summary: UNRESOLVED_TEXT, status: UNRESOLVED_TEXT, quotes: [] };
  }

  const quotes = [];
  for (const req of related) {
    for (const ev of req.evidence) {
      if (ev.quote && !quotes.includes(ev.quote)) quotes.push(ev.quote);
    }
  }

  const joined = stripInternalIds(related.map((r) => r.description).join(" "));
  if (sectionKey === "budget") {
    const snippet = quotes[0] || joined;
    const cleanedSnippet = snippet.replace(/\.$/, "");
    return {
      hasPartial: true,
      summary: `${cleanedSnippet}. Final budget cap to be confirmed.`,
      status: "To be confirmed",
      quotes,
    };
  }
  if (sectionKey === "timeline") {
    const snippet = quotes.length > 1 ? quotes.join("; ") : quotes[0] || joined;
    const cleanedSnippet = snippet.replace(/\.$/, "");
    const suffix = /if |though |depending|extension|extra/i.test(snippet)
      ? "Extension conditions to be confirmed."
      : "Final delivery schedule to be confirmed.";
    return {
      hasPartial: true,
      summary: `${cleanedSnippet}. ${suffix}`,
      status: "To be confirmed",
      quotes,
    };
  }

  return {
    hasPartial: true,
    summary: `${joined.replace(/\.$/, "")}. To be confirmed.`,
    status: "To be confirmed",
    quotes,
  };
}

export function getDisplayMissingExplanation(req) {
  const cat = req?.category || "";
  const map = {
    objectives: "The deeper business goal or success outcome was not specified.",
    scope: "Specific boundaries between included and excluded work have not been defined yet.",
    features: "No specific feature list has been provided yet.",
    constraints: "No quality, performance, or technical limits were stated.",
    budget: "No confirmed budget cap, currency, or fee breakdown was stated.",
    timeline: "No firm launch date or milestone schedule was stated.",
    responsibilities: "Task ownership between the client and developer has not been agreed yet.",
    dependencies: "Required client assets, accounts, or handoff dates were not specified.",
    acceptance_criteria: "No sign-off checklist or definition of done was stated.",
    exclusions: "Out-of-scope items have not been explicitly listed yet.",
    revision_limits: "The number of included feedback or revision rounds was not specified.",
    written_scope_confirmation: "No final approver or written sign-off process was named.",
    payment_tax_checkout: "Currency, tax rules, receipts, and refund expectations were not stated.",
    catalog_inventory: "Product count, variations, and data source were not specified.",
    shipping_fulfillment: "Whether orders use shipping, local pickup, or both was not specified.",
    legal_compliance: "Required privacy, terms, or payment compliance wording was not specified.",
    content_assets: "Who supplies copy, images, and brand assets — and when — was not specified.",
    hosting_deployment: "Domain, hosting account ownership, and launch setup were not specified.",
    responsive_browsers: "Supported devices and web browsers were not specified.",
    data_sources_pipelines: "Source data systems and refresh frequency were not specified.",
    metrics_kpis: "Exact metric definitions and date filters were not specified.",
    role_based_access: "Who can view, update, or manage records was not specified.",
    export_reporting: "Report export formats or sharing needs were not specified.",
    target_platforms_os: "Target mobile platforms and minimum versions were not specified.",
    app_store_submission: "App store account ownership and review handling were not specified.",
    auth_security: "Sign-in method, user permissions, and security expectations were not specified.",
    deployment_environments: "Hosting environments and post-launch support were not specified.",
    design_deliverables_handoff: "Final design formats, screen count, and handover expectations were not specified.",
    brand_guidelines: "Existing brand colors, typography, or style references were not specified.",
  };
  if (map[cat]) return map[cat];
  return `Details for ${getSectionLabel(cat).toLowerCase()} were not included in the request.`;
}

export function formatBriefSectionText(sectionKey, section, options = {}) {
  const { includeHeader = true, includeStatus = true, includeProvenance = false } = options;
  const label = getSectionLabel(sectionKey);
  const status = section?.status || UNRESOLVED_TEXT;
  const value = status === UNRESOLVED_TEXT ? UNRESOLVED_TEXT : section?.value || UNRESOLVED_TEXT;
  const manualTag = includeProvenance && isManuallyEdited(section) ? " [Edited]" : "";

  if (!includeHeader) {
    return `${value}${manualTag}`;
  }
  const statusPart = includeStatus && value !== status ? ` (${status})` : "";
  return `${label}${statusPart}${manualTag}\n${value}`;
}

export function formatQuestionText(question, index = null, options = {}) {
  const { includeReason = true, includeStatus = false, clientFacing = true } = options;
  if (!question) return "";
  const num = index !== null ? `${index + 1}. ` : "";
  const qText = clientFacing ? stripInternalIds(question.question) : question.question;
  const statusTag = includeStatus && question.status && question.status !== "Open" ? ` (${question.status})` : "";
  const lines = [`${num}${qText}${statusTag}`];
  if (includeReason && question.reason) {
    const cleanReason = clientFacing ? cleanClientReason(question.reason) : question.reason;
    if (cleanReason) {
      lines.push(`   Why this matters: ${cleanReason}`);
    }
  }
  return lines.join("\n");
}

export function formatQuestionsListText(questions = [], options = {}) {
  if (!Array.isArray(questions) || questions.length === 0) {
    return "Clarification Questions\nNone currently open.";
  }
  const body = questions.map((q, idx) => formatQuestionText(q, idx, options)).join("\n\n");
  return `Clarification Questions\n\n${body}`;
}

export function formatDeliverablesChecklistText(deliverables = [], options = {}) {
  const { includeIds = false } = options;
  if (!Array.isArray(deliverables) || deliverables.length === 0) {
    return "Deliverables Checklist\n- To be confirmed (no confirmed deliverables yet)";
  }
  const lines = deliverables.map((item) => {
    const mark = item.checked ? "[x]" : "[ ]";
    const refs =
      includeIds && Array.isArray(item.requirement_ids) && item.requirement_ids.length > 0
        ? ` (${item.requirement_ids.join(", ")})`
        : "";
    const sameText =
      item.description &&
      item.description.replace(/\.$/, "").trim().toLowerCase() ===
        item.title.replace(/\.$/, "").trim().toLowerCase();
    return sameText
      ? `- ${mark} ${item.title}${refs}`
      : `- ${mark} ${item.title}${refs}: ${item.description}`;
  });
  return `Deliverables Checklist\n${lines.join("\n")}`;
}

export function formatPendingDecisionsText(pendingDecisions = []) {
  if (!Array.isArray(pendingDecisions) || pendingDecisions.length === 0) {
    return "Outstanding Decisions\n- None currently pending.";
  }
  const lines = pendingDecisions.map((item) => {
    const title = stripInternalIds(item.title);
    const reason = cleanClientReason(item.reason);
    return `- ${title}: ${reason}`;
  });
  return `Outstanding Decisions\n${lines.join("\n")}`;
}

/**
 * Structured, client-facing written scope confirmation document (zero internal IDs).
 */
export function buildWrittenScopeConfirmationDraft(analysis, clientLabel = "") {
  if (!analysis) return UNRESOLVED_TEXT;

  const title = deriveProjectTitle(analysis, clientLabel);
  const brief = analysis.structured_brief || {};
  const deliverables = Array.isArray(analysis.confirmed_deliverables)
    ? analysis.confirmed_deliverables
    : [];
  const pending = Array.isArray(analysis.pending_decisions)
    ? analysis.pending_decisions
    : [];
  const budgetCtx = getPartialContextForSection("budget", analysis);
  const timelineCtx = getPartialContextForSection("timeline", analysis);

  const overviewText =
    brief.objectives && brief.objectives.status !== UNRESOLVED_TEXT
      ? stripInternalIds(brief.objectives.value)
      : "Project overview to be confirmed based on the agreed deliverables below.";

  const lines = [
    `CLIENT SCOPE CONFIRMATION — ${title.toUpperCase()}`,
    "Confirmation Status: Awaiting client confirmation",
    "",
    "1. Project Overview",
    overviewText,
    "",
    "2. Client-Stated Requested Deliverables",
  ];

  if (deliverables.length > 0) {
    for (const item of deliverables) {
      lines.push(`- ${stripInternalIds(item.title)}`);
    }
  } else {
    lines.push("- To be confirmed");
  }

  lines.push("");
  lines.push("3. Budget & Delivery Timeline");
  lines.push(`- Budget: ${budgetCtx.summary}`);
  lines.push(`- Timeline: ${timelineCtx.summary}`);

  lines.push("");
  lines.push("4. Client & Developer Responsibilities");
  const respText =
    brief.responsibilities && brief.responsibilities.status !== UNRESOLVED_TEXT
      ? stripInternalIds(brief.responsibilities.value)
      : "To be confirmed before kickoff (including content, assets, accounts, testing, and deployment).";
  const depText =
    brief.dependencies && brief.dependencies.status !== UNRESOLVED_TEXT
      ? stripInternalIds(brief.dependencies.value)
      : null;
  lines.push(`- Responsibilities: ${respText}`);
  if (depText) {
    lines.push(`- Dependencies: ${depText}`);
  }

  lines.push("");
  lines.push("5. Scope Boundaries & Included Revisions");
  const exclText =
    brief.exclusions && brief.exclusions.status !== UNRESOLVED_TEXT
      ? stripInternalIds(brief.exclusions.value)
      : "Out-of-scope items to be confirmed prior to kickoff.";
  const revText =
    brief.revision_limits && brief.revision_limits.status !== UNRESOLVED_TEXT
      ? stripInternalIds(brief.revision_limits.value)
      : "Included revision rounds to be confirmed.";
  lines.push(`- Out of scope: ${exclText}`);
  lines.push(`- Included revisions: ${revText}`);

  lines.push("");
  lines.push("6. Acceptance Criteria");
  const accText =
    brief.acceptance_criteria && brief.acceptance_criteria.status !== UNRESOLVED_TEXT
      ? stripInternalIds(brief.acceptance_criteria.value)
      : "Conditions for final review and approval to be confirmed.";
  lines.push(accText);

  lines.push("");
  lines.push("7. Important Outstanding Decisions");
  if (pending.length > 0) {
    for (const item of pending) {
      lines.push(`- ${stripInternalIds(item.title)}: ${cleanClientReason(item.reason)}`);
    }
  } else {
    lines.push("- None outstanding.");
  }

  lines.push("");
  lines.push("8. Written Approval Request");
  lines.push(
    "Please review the requested deliverables, boundaries, and outstanding decisions above. Reply in writing to confirm what is agreed, clarify any pending items, and authorise kickoff. Explicitly requested details are not treated as mutually agreed until confirmed."
  );

  lines.push("");
  lines.push("Authorised Approver: To be confirmed");
  lines.push("Confirmation Status: Awaiting client confirmation");

  return lines.join("\n");
}

export function formatScopeConfirmationText(analysis, clientLabel = "") {
  const section = analysis?.structured_brief?.written_scope_confirmation;
  if (
    section &&
    isManuallyEdited(section) &&
    section.status !== UNRESOLVED_TEXT &&
    section.value &&
    section.value !== UNRESOLVED_TEXT
  ) {
    return section.value;
  }
  return buildWrittenScopeConfirmationDraft(analysis, clientLabel);
}

/**
 * Format the entire reviewed brief cleanly for copying.
 */
export function formatCompleteBriefText(analysis, clientLabel = "") {
  if (!analysis) return "";
  const title = deriveProjectTitle(analysis, clientLabel);
  const brief = analysis.structured_brief || {};
  const budgetCtx = getPartialContextForSection("budget", analysis);
  const timelineCtx = getPartialContextForSection("timeline", analysis);

  const lines = [title, ""];

  for (const key of [
    "objectives",
    "scope",
    "features",
    "constraints",
    "responsibilities",
    "dependencies",
    "exclusions",
    "revision_limits",
    "acceptance_criteria",
  ]) {
    const sec = brief[key];
    const value =
      sec && sec.status !== UNRESOLVED_TEXT ? stripInternalIds(sec.value) : UNRESOLVED_TEXT;
    lines.push(`${getSectionLabel(key)}`);
    lines.push(value);
    lines.push("");
  }

  lines.push("Budget");
  lines.push(budgetCtx.summary);
  lines.push("");
  lines.push("Timeline");
  lines.push(timelineCtx.summary);
  lines.push("");

  lines.push(formatDeliverablesChecklistText(analysis.confirmed_deliverables));
  lines.push("");
  lines.push(formatPendingDecisionsText(analysis.pending_decisions));
  lines.push("");
  lines.push(
    formatQuestionsListText(
      (analysis.prioritised_questions || []).filter((q) => q.status === "Open"),
      { includeReason: true, includeStatus: false, clientFacing: true }
    )
  );
  lines.push("");
  lines.push(formatScopeConfirmationText(analysis, clientLabel));

  return lines.join("\n").trim();
}
