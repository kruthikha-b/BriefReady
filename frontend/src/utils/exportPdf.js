/**
 * PDF export utility powered by jsPDF (Owner: Sulakshana).
 *
 * Exports the user's latest edited project brief, deliverables checklist,
 * pending decisions, prioritised clarification questions, and manual-edit
 * provenance clearly separated from source-verified statements.
 */

import { jsPDF } from "jspdf";
import {
  BRIEF_SECTION_ORDER,
  UNRESOLVED_TEXT,
  formatScopeConfirmationText,
  getSectionLabel,
  isManuallyEdited,
} from "./briefFormatters.js";

function sanitizeFilename(raw) {
  const base = String(raw || "briefready-project-brief")
    .toLowerCase()
    .replace(/[^a-z0-9-_]+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
  return `${base || "briefready-project-brief"}.pdf`;
}

export function buildPdfFilename(analysis, prefix = "briefready-brief") {
  const label = analysis?.metadata?.client_label || prefix;
  const datePart = new Date().toISOString().slice(0, 10);
  return sanitizeFilename(`${label}-${datePart}`);
}

/**
 * Build a jsPDF document from the latest edited analysis state.
 * Accepts an injectable jsPDFClass for dependency-free unit testing.
 */
export function buildBriefPdfDocument(analysis, { jsPDFClass = jsPDF } = {}) {
  if (!analysis || typeof analysis !== "object") {
    throw new Error("Cannot export PDF: analysis data is missing.");
  }

  const doc = new jsPDFClass({ unit: "pt", format: "a4" });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const margin = 48;
  const contentWidth = pageWidth - margin * 2;
  let y = margin;

  const ensureSpace = (needed = 24) => {
    if (y + needed > pageHeight - margin) {
      doc.addPage();
      y = margin;
    }
  };

  const writeLines = (text, { size = 10, style = "normal", color = [30, 41, 59], lineHeight = 14, indent = 0 } = {}) => {
    doc.setFont("helvetica", style);
    doc.setFontSize(size);
    doc.setTextColor(color[0], color[1], color[2]);
    const wrapped = doc.splitTextToSize(String(text || ""), contentWidth - indent);
    for (const line of wrapped) {
      ensureSpace(lineHeight);
      doc.text(line, margin + indent, y);
      y += lineHeight;
    }
  };

  const writeHeading = (text) => {
    ensureSpace(48);
    y += 10;
    writeLines(text, { size: 12, style: "bold", color: [15, 23, 42], lineHeight: 16 });
    doc.setDrawColor(203, 213, 225);
    doc.line(margin, y - 3, pageWidth - margin, y - 3);
    y += 6;
  };

  // Header
  writeLines("BriefReady — Project Brief", {
    size: 18,
    style: "bold",
    color: [15, 23, 42],
    lineHeight: 24,
  });

  if (Array.isArray(analysis.project_types) && analysis.project_types.length > 0) {
    writeLines(`Project Type(s): ${analysis.project_types.join(", ")}`, {
      size: 10,
      color: [71, 85, 105],
      lineHeight: 14,
    });
  }
  if (analysis.readiness) {
    writeLines(
      `Requirement Completeness: ${analysis.readiness.score}/100 (${analysis.readiness.level})`,
      { size: 10, color: [71, 85, 105], lineHeight: 14 }
    );
  }
  if (analysis?.provenance?.manual_edits_present) {
    writeLines(
      "Notice: This export includes manual edits marked [Manually edited], separate from source-verified client statements.",
      { size: 9, style: "italic", color: [146, 64, 14], lineHeight: 13 }
    );
  }
  y += 6;

  // 12-section Structured Brief (written_scope_confirmation rendered at end)
  writeHeading("Structured Project Brief");
  const brief = analysis.structured_brief || {};
  for (const key of BRIEF_SECTION_ORDER) {
    if (key === "written_scope_confirmation") continue;
    const section = brief[key] || { value: UNRESOLVED_TEXT, status: UNRESOLVED_TEXT };
    const status = section.status || UNRESOLVED_TEXT;
    const value = status === UNRESOLVED_TEXT ? UNRESOLVED_TEXT : section.value || UNRESOLVED_TEXT;
    const manualTag = isManuallyEdited(section) ? " [Manually edited]" : "";

    writeLines(`${getSectionLabel(key)} (${status})${manualTag}`, {
      size: 10,
      style: "bold",
      color: [30, 41, 59],
      lineHeight: 14,
    });
    writeLines(value, { size: 9.5, color: [51, 65, 85], lineHeight: 13, indent: 8 });
    y += 4;
  }

  // Confirmed Deliverables Checklist
  writeHeading("Confirmed Deliverables Checklist");
  const deliverables = Array.isArray(analysis.confirmed_deliverables)
    ? analysis.confirmed_deliverables
    : [];
  if (deliverables.length === 0) {
    writeLines("To be confirmed (no verified confirmed deliverables).", {
      size: 9.5,
      color: [71, 85, 105],
      lineHeight: 13,
    });
  } else {
    for (const item of deliverables) {
      const box = item.checked ? "[x]" : "[ ]";
      const manualTag = isManuallyEdited(item) ? " [Manually edited]" : "";
      const refs =
        Array.isArray(item.requirement_ids) && item.requirement_ids.length > 0
          ? ` (${item.requirement_ids.join(", ")})`
          : "";
      writeLines(`${box} ${item.title}${manualTag}${refs}`, {
        size: 9.5,
        style: "bold",
        color: [30, 41, 59],
        lineHeight: 13,
      });
      writeLines(item.description, {
        size: 9,
        color: [71, 85, 105],
        lineHeight: 12,
        indent: 14,
      });
      y += 2;
    }
  }

  // Pending Decisions
  writeHeading("Pending Decisions");
  const pending = Array.isArray(analysis.pending_decisions)
    ? analysis.pending_decisions
    : [];
  if (pending.length === 0) {
    writeLines("None.", { size: 9.5, color: [71, 85, 105], lineHeight: 13 });
  } else {
    for (const item of pending) {
      const qRef = item.question_id ? ` [Ref: ${item.question_id}]` : "";
      writeLines(`- [${item.status}] ${item.title}${qRef}: ${item.reason}`, {
        size: 9.5,
        color: [51, 65, 85],
        lineHeight: 13,
      });
    }
  }

  // Clarification Questions
  writeHeading("Prioritised Clarification Questions");
  const questions = Array.isArray(analysis.prioritised_questions)
    ? analysis.prioritised_questions
    : [];
  if (questions.length === 0) {
    writeLines("None.", { size: 9.5, color: [71, 85, 105], lineHeight: 13 });
  } else {
    for (const q of questions) {
      const manualTag = isManuallyEdited(q) ? " [Manually edited]" : "";
      writeLines(`${q.id} [${q.priority}] (${q.status})${manualTag}: ${q.question}`, {
        size: 9.5,
        style: "bold",
        color: [30, 41, 59],
        lineHeight: 13,
      });
      if (q.reason) {
        writeLines(q.reason, { size: 9, color: [71, 85, 105], lineHeight: 12, indent: 12 });
      }
      y += 2;
    }
  }

  // Written Scope Confirmation
  writeHeading("Written Scope Confirmation");
  writeLines(formatScopeConfirmationText(analysis), {
    size: 9,
    color: [51, 65, 85],
    lineHeight: 13,
  });

  // Original Source Evidence & Request Provenance (immutable quotes preserved verbatim)
  const groundedRequirements = (
    Array.isArray(analysis.requirements) ? analysis.requirements : []
  ).filter((r) => Array.isArray(r.evidence) && r.evidence.length > 0);
  const prov = analysis?.provenance || {};

  if (groundedRequirements.length > 0 || prov.original_request_sha256 || prov.analysis_id) {
    writeHeading("Original Source Evidence & Provenance");
    if (prov.analysis_id || prov.model_version) {
      const metaParts = [];
      if (prov.analysis_id) metaParts.push(`Analysis ID: ${prov.analysis_id}`);
      if (prov.model_version) metaParts.push(`Model: ${prov.model_version}`);
      writeLines(metaParts.join(" | "), { size: 8.5, color: [71, 85, 105], lineHeight: 12 });
    }
    if (prov.original_request_sha256) {
      writeLines(`Original Request SHA-256: ${prov.original_request_sha256}`, {
        size: 8,
        color: [71, 85, 105],
        lineHeight: 11,
      });
    }
    if (groundedRequirements.length > 0) {
      writeLines(
        "Note: Exact quotation matching verifies string presence only and does not prove semantic correctness.",
        { size: 8, style: "italic", color: [100, 116, 139], lineHeight: 11 }
      );
      y += 3;
      for (const req of groundedRequirements) {
        const matchLabel = req.verification?.quote_matched_exactly
          ? "exact quote match"
          : "quote unverified";
        const semanticLabel = req.verification?.semantic_verified
          ? "semantic verified"
          : "semantic unverified";
        writeLines(
          `${req.id} [${req.status}] (${getSectionLabel(req.category)}) — ${matchLabel}; ${semanticLabel}`,
          { size: 8.5, style: "bold", color: [30, 41, 59], lineHeight: 12 }
        );
        for (const ev of req.evidence) {
          const loc = ev.line_number ? `Line ${ev.line_number} [${ev.start_char}-${ev.end_char}]` : `[${ev.start_char}-${ev.end_char}]`;
          writeLines(`${loc}: "${ev.quote}"`, {
            size: 8.5,
            color: [71, 85, 105],
            lineHeight: 11.5,
            indent: 10,
          });
        }
        y += 2;
      }
    }
  }

  // Provenance summary
  const history = prov.edit_history || [];
  if (history.length > 0) {
    writeHeading(`Manual Edit Provenance (${history.length})`);
    for (const entry of history) {
      writeLines(
        `${entry.edit_id} | ${entry.target_path} | by ${entry.edited_by} at ${entry.edited_at}`,
        { size: 8.5, color: [71, 85, 105], lineHeight: 12 }
      );
    }
  }

  return doc;
}

/**
 * Generate and trigger browser download of the project brief PDF.
 */
export function exportBriefToPdf(analysis, options = {}) {
  const { filename = buildPdfFilename(analysis), jsPDFClass = jsPDF } = options;
  const doc = buildBriefPdfDocument(analysis, { jsPDFClass });
  doc.save(filename);
  return { ok: true, filename };
}
