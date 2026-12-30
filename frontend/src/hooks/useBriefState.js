/**
 * Pure editing state reducer and React hook for BriefReady workflow state.
 * Owner: Sulakshana.
 *
 * Integrity invariants enforced on every edit:
 * - original_request_text and original source evidence quotations are immutable.
 * - Every manual edit is tracked in item.edit_provenance AND provenance.edit_history.
 * - Manual edits are never silently converted into source-verified statements.
 * - confirmed_deliverables may only reference existing Confirmed requirements.
 * - Unresolved brief sections (status === "To be confirmed") must have value "To be confirmed".
 * - Dependent updates never silently overwrite the user's manually edited fields.
 */

import { useCallback, useMemo, useReducer } from "react";
import {
  BRIEF_SECTION_ORDER,
  UNRESOLVED_TEXT,
  buildWrittenScopeConfirmationDraft,
  copyAllQuestions,
  copyBriefSection,
  copyCompleteBrief,
  copyQuestion,
  copyScopeConfirmation,
  exportBriefToPdf,
  isManuallyEdited,
} from "../utils/index.js";

function deepClone(value) {
  return value === null || value === undefined ? value : JSON.parse(JSON.stringify(value));
}

function nowIso() {
  return new Date().toISOString();
}

function nextId(items, prefix) {
  let max = 0;
  for (const item of items || []) {
    const match = String(item?.id || item?.edit_id || "").match(/(\d+)$/);
    if (match) {
      const n = Number.parseInt(match[1], 10);
      if (n > max) max = n;
    }
  }
  return `${prefix}-${String(max + 1).padStart(3, "0")}`;
}

function normalizeAnalysis(rawAnalysis) {
  if (!rawAnalysis) return null;
  const cloned = deepClone(rawAnalysis);
  cloned.requirements = Array.isArray(cloned.requirements) ? cloned.requirements : [];
  cloned.prioritised_questions = Array.isArray(cloned.prioritised_questions)
    ? cloned.prioritised_questions
    : [];
  cloned.confirmed_deliverables = (
    Array.isArray(cloned.confirmed_deliverables) ? cloned.confirmed_deliverables : []
  ).map((item) => ({
    ...item,
    checked: Boolean(item.checked),
  }));
  cloned.pending_decisions = Array.isArray(cloned.pending_decisions)
    ? cloned.pending_decisions
    : [];
  cloned.provenance = {
    ...(cloned.provenance || {}),
    edit_history: Array.isArray(cloned.provenance?.edit_history)
      ? cloned.provenance.edit_history
      : [],
    manual_edits_present: Boolean(cloned.provenance?.manual_edits_present),
  };
  return cloned;
}

function appendEditLog(provenance, { targetPath, previousValue, newValue, editedBy, reason, editedAt }) {
  const history = Array.isArray(provenance.edit_history) ? [...provenance.edit_history] : [];
  const entry = {
    edit_id: nextId(history, "EDIT"),
    target_path: targetPath,
    previous_value: String(previousValue ?? ""),
    new_value: String(newValue ?? ""),
    edited_by: editedBy || "user",
    edited_at: editedAt,
    reason: reason || null,
  };
  history.push(entry);
  return {
    ...provenance,
    manual_edits_present: true,
    last_edited_at: editedAt,
    edit_history: history,
  };
}

function makeManualProvenance(previousValue, editedBy, editedAt, note) {
  return {
    source: "manual_edit",
    edited_at: editedAt,
    edited_by: editedBy || "user",
    previous_value: String(previousValue ?? ""),
    note: note || "Manually edited in workspace; does not alter original client request text.",
  };
}

/**
 * Create initial state with an immutable snapshot of the original extracted analysis.
 */
export function createInitialBriefState(rawAnalysis) {
  const normalized = normalizeAnalysis(rawAnalysis);
  return {
    analysis: normalized,
    originalSnapshot: normalized ? deepClone(normalized) : null,
    error: null,
  };
}

/**
 * Refresh written_scope_confirmation ONLY when the user has not manually edited it
 * (unless force=true).
 */
function maybeRefreshScopeConfirmation(analysis, { force = false } = {}) {
  const current = analysis.structured_brief?.written_scope_confirmation;
  if (!force && isManuallyEdited(current)) {
    return analysis;
  }
  const hasDeliverables = (analysis.confirmed_deliverables || []).length > 0;
  const nextStatus = hasDeliverables ? "Partial" : "To be confirmed";
  const nextValue = hasDeliverables
    ? buildWrittenScopeConfirmationDraft(analysis)
    : UNRESOLVED_TEXT;

  return {
    ...analysis,
    structured_brief: {
      ...analysis.structured_brief,
      written_scope_confirmation: {
        ...(current || {}),
        value: nextValue,
        status: nextStatus,
        requirement_ids: Array.from(
          new Set(
            (analysis.confirmed_deliverables || []).flatMap((d) => d.requirement_ids || [])
          )
        ),
        edit_provenance: current?.edit_provenance || {
          source: "ai_extracted",
          edited_at: null,
          edited_by: null,
          previous_value: null,
          note: null,
        },
      },
    },
  };
}

export function briefStateReducer(state, action) {
  const { analysis } = state;

  if (action.type === "CLEAR_ERROR") {
    return { ...state, error: null };
  }

  if (action.type === "LOAD_ANALYSIS") {
    return createInitialBriefState(action.payload);
  }

  if (!analysis) {
    return { ...state, error: "No analysis is currently loaded." };
  }

  if (action.type === "RESET_TO_ORIGINAL") {
    if (!state.originalSnapshot) return state;
    return {
      analysis: deepClone(state.originalSnapshot),
      originalSnapshot: state.originalSnapshot,
      error: null,
    };
  }

  const editedAt = action.editedAt || nowIso();
  const editedBy = action.editedBy || "user";

  switch (action.type) {
    case "UPDATE_REQUIREMENT": {
      const { id, patch = {}, note } = action;
      const idx = analysis.requirements.findIndex((r) => r.id === id);
      if (idx === -1) {
        return { ...state, error: `Requirement '${id}' not found.` };
      }

      const existing = analysis.requirements[idx];
      const nextStatus = patch.status ?? existing.status;

      // Preserve original evidence & original_request_text verbatim!
      const updated = {
        ...existing,
        description: patch.description !== undefined ? patch.description : existing.description,
        status: nextStatus,
        clarification_needed:
          patch.clarification_needed !== undefined
            ? patch.clarification_needed
            : existing.clarification_needed,
        // Never overwrite source evidence from an edit!
        evidence: existing.evidence,
        // Manual edit must NOT silently mark semantic_verified=true.
        verification: {
          ...existing.verification,
          semantic_verified:
            patch.description !== undefined || nextStatus !== existing.status
              ? false
              : existing.verification?.semantic_verified ?? false,
        },
        edit_provenance: makeManualProvenance(
          `${existing.status}: ${existing.description}`,
          editedBy,
          editedAt,
          note || "Requirement edited manually; original source quotation preserved verbatim."
        ),
      };

      const requirements = [...analysis.requirements];
      requirements[idx] = updated;

      let confirmedDeliverables = [...analysis.confirmed_deliverables];
      let pendingDecisions = [...analysis.pending_decisions];

      // Maintain deliverable integrity if a Confirmed requirement is downgraded.
      if (existing.status === "Confirmed" && nextStatus !== "Confirmed") {
        confirmedDeliverables = confirmedDeliverables.filter((del) => {
          const refs = del.requirement_ids || [];
          return !refs.includes(id);
        });
        const alreadyPending = pendingDecisions.some((p) => (p.requirement_ids || []).includes(id));
        if (!alreadyPending) {
          pendingDecisions.push({
            id: nextId(pendingDecisions, "PND"),
            title: `Review ${existing.category.replace(/_/g, " ")} (${id})`,
            category: existing.category,
            reason: `Status manually changed from Confirmed to ${nextStatus}; removed from confirmed deliverables.`,
            requirement_ids: [id],
            status: nextStatus === "Missing" ? "Missing" : "Unclear",
            question_id: null,
          });
        }
      } else if (existing.status !== "Confirmed" && nextStatus === "Confirmed") {
        // Remove from pending decisions when explicitly promoted by user,
        // while keeping manual_edit provenance visible.
        pendingDecisions = pendingDecisions.filter(
          (p) => !(p.requirement_ids || []).every((rid) => rid === id) || (p.requirement_ids || []).length === 0
        );
      }

      const provenance = appendEditLog(analysis.provenance, {
        targetPath: `requirements.${id}`,
        previousValue: `${existing.status}: ${existing.description}`,
        newValue: `${updated.status}: ${updated.description}`,
        editedBy,
        editedAt,
        reason: note || "Manual requirement edit",
      });

      const nextAnalysis = maybeRefreshScopeConfirmation({
        ...analysis,
        requirements,
        confirmed_deliverables: confirmedDeliverables,
        pending_decisions: pendingDecisions,
        provenance,
      });
      return { ...state, analysis: nextAnalysis, error: null };
    }

    case "UPDATE_QUESTION": {
      const { id, patch = {}, note } = action;
      const idx = analysis.prioritised_questions.findIndex((q) => q.id === id);
      if (idx === -1) {
        return { ...state, error: `Question '${id}' not found.` };
      }

      const existing = analysis.prioritised_questions[idx];
      const updated = {
        ...existing,
        question: patch.question !== undefined ? patch.question : existing.question,
        priority: patch.priority !== undefined ? patch.priority : existing.priority,
        category: patch.category !== undefined ? patch.category : existing.category,
        reason: patch.reason !== undefined ? patch.reason : existing.reason,
        status: patch.status !== undefined ? patch.status : existing.status,
        requirement_ids:
          patch.requirement_ids !== undefined
            ? [...patch.requirement_ids]
            : existing.requirement_ids,
        edit_provenance: makeManualProvenance(
          `${existing.status}: ${existing.question}`,
          editedBy,
          editedAt,
          note || "Clarification question edited manually."
        ),
      };

      const prioritised_questions = [...analysis.prioritised_questions];
      prioritised_questions[idx] = updated;

      const provenance = appendEditLog(analysis.provenance, {
        targetPath: `prioritised_questions.${id}`,
        previousValue: `${existing.status}: ${existing.question}`,
        newValue: `${updated.status}: ${updated.question}`,
        editedBy,
        editedAt,
        reason: note || "Manual question edit",
      });

      return {
        ...state,
        analysis: { ...analysis, prioritised_questions, provenance },
        error: null,
      };
    }

    case "ADD_QUESTION": {
      const { question, priority = "Medium", category = "scope", reason = "Added manually for client review.", requirement_ids = [] } = action;
      const trimmed = String(question || "").trim();
      if (!trimmed) {
        return { ...state, error: "Question text cannot be empty." };
      }
      const newQuestion = {
        id: nextId(analysis.prioritised_questions, "Q"),
        priority,
        category,
        question: trimmed.endsWith("?") ? trimmed : `${trimmed}?`,
        reason,
        requirement_ids: Array.isArray(requirement_ids) ? [...requirement_ids] : [],
        status: "Open",
        edit_provenance: makeManualProvenance("", editedBy, editedAt, "Question added manually."),
      };
      const provenance = appendEditLog(analysis.provenance, {
        targetPath: `prioritised_questions.${newQuestion.id}`,
        previousValue: "",
        newValue: newQuestion.question,
        editedBy,
        editedAt,
        reason: "Added manual clarification question",
      });
      return {
        ...state,
        analysis: {
          ...analysis,
          prioritised_questions: [...analysis.prioritised_questions, newQuestion],
          provenance,
        },
        error: null,
      };
    }

    case "REMOVE_QUESTION": {
      const { id } = action;
      const existing = analysis.prioritised_questions.find((q) => q.id === id);
      if (!existing) return state;
      const prioritised_questions = analysis.prioritised_questions.filter((q) => q.id !== id);
      const pending_decisions = analysis.pending_decisions.map((p) =>
        p.question_id === id ? { ...p, question_id: null } : p
      );
      const provenance = appendEditLog(analysis.provenance, {
        targetPath: `prioritised_questions.${id}`,
        previousValue: existing.question,
        newValue: "[removed]",
        editedBy,
        editedAt,
        reason: "Removed clarification question",
      });
      return {
        ...state,
        analysis: { ...analysis, prioritised_questions, pending_decisions, provenance },
        error: null,
      };
    }

    case "UPDATE_BRIEF_SECTION":
    case "UPDATE_SCOPE_CONFIRMATION": {
      const sectionKey =
        action.type === "UPDATE_SCOPE_CONFIRMATION"
          ? "written_scope_confirmation"
          : action.sectionKey;

      if (!BRIEF_SECTION_ORDER.includes(sectionKey)) {
        return { ...state, error: `Unknown brief section '${sectionKey}'.` };
      }

      const existing = analysis.structured_brief?.[sectionKey] || {
        value: UNRESOLVED_TEXT,
        status: UNRESOLVED_TEXT,
        requirement_ids: [],
      };

      const requestedStatus = action.status ?? existing.status;
      const rawValue = action.value !== undefined ? String(action.value) : existing.value;

      // Enforce invariant: unresolved sections MUST say exactly "To be confirmed".
      const finalValue =
        requestedStatus === UNRESOLVED_TEXT || !rawValue.trim()
          ? UNRESOLVED_TEXT
          : rawValue;
      const finalStatus =
        finalValue === UNRESOLVED_TEXT ? UNRESOLVED_TEXT : requestedStatus;

      const updatedSection = {
        ...existing,
        value: finalValue,
        status: finalStatus,
        edit_provenance: makeManualProvenance(
          existing.value,
          editedBy,
          editedAt,
          action.note || "Brief section edited manually; original client request unchanged."
        ),
      };

      const structured_brief = {
        ...analysis.structured_brief,
        [sectionKey]: updatedSection,
      };

      const provenance = appendEditLog(analysis.provenance, {
        targetPath: `structured_brief.${sectionKey}.value`,
        previousValue: existing.value,
        newValue: finalValue,
        editedBy,
        editedAt,
        reason: action.note || `Manual edit to ${sectionKey}`,
      });

      let nextAnalysis = { ...analysis, structured_brief, provenance };
      if (sectionKey !== "written_scope_confirmation") {
        // Keep draft scope confirmation consistent unless the user edited it manually.
        nextAnalysis = maybeRefreshScopeConfirmation(nextAnalysis);
      }

      return { ...state, analysis: nextAnalysis, error: null };
    }

    case "TOGGLE_DELIVERABLE_CHECKED": {
      const { id } = action;
      const confirmed_deliverables = analysis.confirmed_deliverables.map((d) =>
        d.id === id ? { ...d, checked: !d.checked } : d
      );
      return {
        ...state,
        analysis: { ...analysis, confirmed_deliverables },
        error: null,
      };
    }

    case "UPDATE_DELIVERABLE": {
      const { id, patch = {}, note } = action;
      const idx = analysis.confirmed_deliverables.findIndex((d) => d.id === id);
      if (idx === -1) {
        return { ...state, error: `Deliverable '${id}' not found.` };
      }
      const existing = analysis.confirmed_deliverables[idx];
      const updated = {
        ...existing,
        title: patch.title !== undefined ? patch.title : existing.title,
        description: patch.description !== undefined ? patch.description : existing.description,
        edit_provenance: makeManualProvenance(
          `${existing.title}: ${existing.description}`,
          editedBy,
          editedAt,
          note || "Deliverable edited manually."
        ),
      };
      const confirmed_deliverables = [...analysis.confirmed_deliverables];
      confirmed_deliverables[idx] = updated;
      const provenance = appendEditLog(analysis.provenance, {
        targetPath: `confirmed_deliverables.${id}`,
        previousValue: `${existing.title}: ${existing.description}`,
        newValue: `${updated.title}: ${updated.description}`,
        editedBy,
        editedAt,
        reason: note || "Manual deliverable edit",
      });
      const nextAnalysis = maybeRefreshScopeConfirmation({
        ...analysis,
        confirmed_deliverables,
        provenance,
      });
      return { ...state, analysis: nextAnalysis, error: null };
    }

    case "ADD_DELIVERABLE": {
      const { title, description, requirement_ids = [], note } = action;
      const reqIds = Array.isArray(requirement_ids) ? requirement_ids : [];
      if (reqIds.length === 0) {
        return {
          ...state,
          error: "Confirmed deliverables must link to at least one Confirmed requirement ID.",
        };
      }
      const reqMap = new Map(analysis.requirements.map((r) => [r.id, r]));
      for (const rid of reqIds) {
        const req = reqMap.get(rid);
        if (!req) {
          return {
            ...state,
            error: `Cannot add deliverable: requirement '${rid}' does not exist.`,
          };
        }
        if (req.status !== "Confirmed") {
          return {
            ...state,
            error: `Cannot add deliverable linked to '${rid}' (${req.status}). Only Confirmed requirements may become deliverables.`,
          };
        }
      }
      const newDeliverable = {
        id: nextId(analysis.confirmed_deliverables, "DEL"),
        title: String(title || "").trim() || "Confirmed Deliverable",
        description: String(description || "").trim() || "Confirmed scope item.",
        requirement_ids: [...reqIds],
        status: "Confirmed",
        checked: false,
        edit_provenance: makeManualProvenance(
          "",
          editedBy,
          editedAt,
          note || "Deliverable added manually referencing Confirmed requirement(s)."
        ),
      };
      const provenance = appendEditLog(analysis.provenance, {
        targetPath: `confirmed_deliverables.${newDeliverable.id}`,
        previousValue: "",
        newValue: `${newDeliverable.title} (${reqIds.join(", ")})`,
        editedBy,
        editedAt,
        reason: note || "Added confirmed deliverable",
      });
      const nextAnalysis = maybeRefreshScopeConfirmation({
        ...analysis,
        confirmed_deliverables: [...analysis.confirmed_deliverables, newDeliverable],
        provenance,
      });
      return { ...state, analysis: nextAnalysis, error: null };
    }

    case "REMOVE_DELIVERABLE": {
      const { id } = action;
      const existing = analysis.confirmed_deliverables.find((d) => d.id === id);
      if (!existing) return state;
      const confirmed_deliverables = analysis.confirmed_deliverables.filter((d) => d.id !== id);
      const provenance = appendEditLog(analysis.provenance, {
        targetPath: `confirmed_deliverables.${id}`,
        previousValue: existing.title,
        newValue: "[removed]",
        editedBy,
        editedAt,
        reason: "Removed deliverable from checklist",
      });
      const nextAnalysis = maybeRefreshScopeConfirmation({
        ...analysis,
        confirmed_deliverables,
        provenance,
      });
      return { ...state, analysis: nextAnalysis, error: null };
    }

    case "UPDATE_PENDING_DECISION": {
      const { id, patch = {} } = action;
      const idx = analysis.pending_decisions.findIndex((p) => p.id === id);
      if (idx === -1) return state;
      const existing = analysis.pending_decisions[idx];
      const updated = { ...existing, ...patch, id: existing.id };
      const pending_decisions = [...analysis.pending_decisions];
      pending_decisions[idx] = updated;
      const provenance = appendEditLog(analysis.provenance, {
        targetPath: `pending_decisions.${id}`,
        previousValue: existing.title,
        newValue: updated.title,
        editedBy,
        editedAt,
        reason: "Updated pending decision",
      });
      const nextAnalysis = maybeRefreshScopeConfirmation({
        ...analysis,
        pending_decisions,
        provenance,
      });
      return { ...state, analysis: nextAnalysis, error: null };
    }

    case "SYNC_WRITTEN_SCOPE_CONFIRMATION": {
      const nextAnalysis = maybeRefreshScopeConfirmation(analysis, { force: true });
      return { ...state, analysis: nextAnalysis, error: null };
    }

    default:
      return state;
  }
}

/**
 * Reusable React hook managing editable BriefReady workspace state,
 * manual-edit provenance, copy helpers, and jsPDF export.
 */
export function useBriefState(initialAnalysis = null, options = {}) {
  const { defaultEditedBy = "user" } = options;
  const [state, dispatch] = useReducer(
    briefStateReducer,
    initialAnalysis,
    createInitialBriefState
  );

  const loadAnalysis = useCallback(
    (payload) => dispatch({ type: "LOAD_ANALYSIS", payload }),
    []
  );
  const resetToOriginal = useCallback(
    () => dispatch({ type: "RESET_TO_ORIGINAL" }),
    []
  );
  const clearError = useCallback(() => dispatch({ type: "CLEAR_ERROR" }), []);

  const updateRequirement = useCallback(
    (id, patch, note, editedBy = defaultEditedBy) =>
      dispatch({ type: "UPDATE_REQUIREMENT", id, patch, note, editedBy }),
    [defaultEditedBy]
  );

  const updateQuestion = useCallback(
    (id, patch, note, editedBy = defaultEditedBy) =>
      dispatch({ type: "UPDATE_QUESTION", id, patch, note, editedBy }),
    [defaultEditedBy]
  );

  const addQuestion = useCallback(
    (questionData, editedBy = defaultEditedBy) =>
      dispatch({ type: "ADD_QUESTION", ...questionData, editedBy }),
    [defaultEditedBy]
  );

  const removeQuestion = useCallback(
    (id, editedBy = defaultEditedBy) =>
      dispatch({ type: "REMOVE_QUESTION", id, editedBy }),
    [defaultEditedBy]
  );

  const updateBriefSection = useCallback(
    (sectionKey, value, status, note, editedBy = defaultEditedBy) =>
      dispatch({
        type: "UPDATE_BRIEF_SECTION",
        sectionKey,
        value,
        status,
        note,
        editedBy,
      }),
    [defaultEditedBy]
  );

  const updateScopeConfirmation = useCallback(
    (value, status = "Partial", note, editedBy = defaultEditedBy) =>
      dispatch({
        type: "UPDATE_SCOPE_CONFIRMATION",
        value,
        status,
        note,
        editedBy,
      }),
    [defaultEditedBy]
  );

  const syncScopeConfirmation = useCallback(
    () => dispatch({ type: "SYNC_WRITTEN_SCOPE_CONFIRMATION" }),
    []
  );

  const toggleDeliverable = useCallback(
    (id) => dispatch({ type: "TOGGLE_DELIVERABLE_CHECKED", id }),
    []
  );

  const updateDeliverable = useCallback(
    (id, patch, note, editedBy = defaultEditedBy) =>
      dispatch({ type: "UPDATE_DELIVERABLE", id, patch, note, editedBy }),
    [defaultEditedBy]
  );

  const addDeliverable = useCallback(
    (deliverableData, editedBy = defaultEditedBy) =>
      dispatch({ type: "ADD_DELIVERABLE", ...deliverableData, editedBy }),
    [defaultEditedBy]
  );

  const removeDeliverable = useCallback(
    (id, editedBy = defaultEditedBy) =>
      dispatch({ type: "REMOVE_DELIVERABLE", id, editedBy }),
    [defaultEditedBy]
  );

  const updatePendingDecision = useCallback(
    (id, patch, editedBy = defaultEditedBy) =>
      dispatch({ type: "UPDATE_PENDING_DECISION", id, patch, editedBy }),
    [defaultEditedBy]
  );

  const derived = useMemo(() => {
    const a = state.analysis;
    const history = a?.provenance?.edit_history || [];
    const hasManualEdits = Boolean(a?.provenance?.manual_edits_present) || history.length > 0;
    return {
      hasManualEdits,
      manualEditCount: history.length,
      originalRequestText: a?.original_request_text || "",
    };
  }, [state.analysis]);

  const copySection = useCallback(
    (sectionKey) =>
      copyBriefSection(sectionKey, state.analysis?.structured_brief?.[sectionKey]),
    [state.analysis]
  );
  const copyQuestionById = useCallback(
    (id) => {
      const list = state.analysis?.prioritised_questions || [];
      const idx = list.findIndex((q) => q.id === id);
      return idx === -1 ? Promise.resolve({ ok: false, error: "Question not found." }) : copyQuestion(list[idx], idx);
    },
    [state.analysis]
  );
  const copyQuestions = useCallback(
    (opts) => copyAllQuestions(state.analysis?.prioritised_questions || [], opts),
    [state.analysis]
  );
  const copyConfirmation = useCallback(
    () => copyScopeConfirmation(state.analysis),
    [state.analysis]
  );
  const copyFullBrief = useCallback(
    () => copyCompleteBrief(state.analysis),
    [state.analysis]
  );
  const exportPdf = useCallback(
    (opts) => exportBriefToPdf(state.analysis, opts),
    [state.analysis]
  );

  return {
    analysis: state.analysis,
    originalSnapshot: state.originalSnapshot,
    error: state.error,
    ...derived,
    loadAnalysis,
    resetToOriginal,
    clearError,
    updateRequirement,
    updateQuestion,
    addQuestion,
    removeQuestion,
    updateBriefSection,
    updateScopeConfirmation,
    syncScopeConfirmation,
    toggleDeliverable,
    updateDeliverable,
    addDeliverable,
    removeDeliverable,
    updatePendingDecision,
    copySection,
    copyQuestionById,
    copyQuestions,
    copyConfirmation,
    copyFullBrief,
    exportPdf,
  };
}
