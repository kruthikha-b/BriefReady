/**
 * Professional A4 PDF export utility powered by jsPDF.
 *
 * Supports two clean modes:
 * - "client": Client-ready brief (no technical IDs, hashes, model metadata,
 *   character offsets, or internal diagnostics).
 * - "detailed": Detailed analysis report including evidence quotations,
 *   readiness assessment, blockers, risks, and technical provenance.
 */

import { jsPDF } from "jspdf";
import {
  BR_LOGO_HEIGHT,
  BR_LOGO_PDF_DATA_URL,
  BR_LOGO_WIDTH,
} from "../assets/brLogoData.js";
import {
  BRIEF_SECTION_ORDER,
  UNRESOLVED_TEXT,
  cleanClientReason,
  deriveProjectTitle,
  formatScopeConfirmationText,
  getPartialContextForSection,
  getSectionLabel,
  isManuallyEdited,
  stripInternalIds,
} from "./briefFormatters.js";

const COLORS = {
  ink: [16, 24, 48], // #101830 brand navy
  body: [51, 65, 85], // slate-700
  muted: [100, 116, 139], // slate-500
  accent: [84, 72, 184], // #5448B8 brand indigo
  accentSoft: [238, 237, 250], // subtle indigo tint
  border: [203, 213, 225], // slate-300
  surface: [247, 248, 251], // #F7F8FB off-white
  green: [4, 120, 87], // emerald-700
  amber: [180, 83, 9], // amber-700
  red: [190, 18, 60], // rose-700
};

/**
 * Normalize characters that jsPDF's built-in Helvetica (WinAnsi) cannot render
 * so currency symbols and typography never appear as garbled boxes.
 */
function pdfSafeText(raw) {
  return String(raw ?? "")
    .replace(/₹\s*(\d[\d,]*(?:\.\d+)?)\s*INR\b/gi, "INR $1")
    .replace(/₹/g, "INR ")
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/[\u201C\u201D]/g, '"')
    .replace(/[\u2013\u2014]/g, "-")
    .replace(/\u2026/g, "...")
    .replace(/\u00A0/g, " ")
    .replace(/[^\x09\x0A\x0D\x20-\x7E\xA1-\xFF\u20AC]/g, "");
}

function sanitizeFilename(raw) {
  const base = String(raw || "briefready-project-brief")
    .toLowerCase()
    .replace(/[^a-z0-9-_]+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
  return `${base || "briefready-project-brief"}.pdf`;
}

export function buildPdfFilename(analysis, prefix = "briefready-brief", mode = "client") {
  const label = analysis?.metadata?.client_label || prefix;
  const suffix = mode === "detailed" ? "detailed-report" : "client-brief";
  const datePart = new Date().toISOString().slice(0, 10);
  return sanitizeFilename(`${label}-${suffix}-${datePart}`);
}

/**
 * Build a polished A4 jsPDF document from the latest edited analysis state.
 * Accepts an injectable jsPDFClass for dependency-free unit testing.
 */
export function buildBriefPdfDocument(
  analysis,
  { jsPDFClass = jsPDF, mode = "client", clientLabel = "" } = {}
) {
  if (!analysis || typeof analysis !== "object") {
    throw new Error("Cannot export PDF: analysis data is missing.");
  }

  const isDetailed = mode === "detailed";
  const projectTitle = pdfSafeText(deriveProjectTitle(analysis, clientLabel));
  const doc = new jsPDFClass({ unit: "pt", format: "a4" });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const margin = 46;
  const contentWidth = pageWidth - margin * 2;
  const topY = 56;
  const bottomLimit = pageHeight - 48;
  let y = 44;

  const ensureSpace = (needed = 24) => {
    if (y + needed > bottomLimit) {
      doc.addPage();
      y = topY;
    }
  };

  const setFont = (size = 9.5, style = "normal", color = COLORS.body) => {
    doc.setFont("helvetica", style);
    doc.setFontSize(size);
    doc.setTextColor(color[0], color[1], color[2]);
  };

  const writeText = (
    rawText,
    { size = 9.5, style = "normal", color = COLORS.body, lineHeight = 13.5, indent = 0, maxWidth = null } = {}
  ) => {
    const safe = pdfSafeText(rawText);
    if (!safe.trim()) return;
    setFont(size, style, color);
    const width = (maxWidth ?? contentWidth - indent);
    const lines = doc.splitTextToSize(safe, width);
    for (const line of lines) {
      ensureSpace(lineHeight);
      doc.text(line, margin + indent, y);
      y += lineHeight;
    }
  };

  const writeHeading = (title, minBodySpace = 44) => {
    ensureSpace(24 + minBodySpace);
    y += 7;
    setFont(12, "bold", COLORS.ink);
    doc.text(pdfSafeText(title), margin, y);
    y += 4.5;
    doc.setDrawColor(...COLORS.accent);
    doc.setLineWidth(1.2);
    doc.line(margin, y, margin + 40, y);
    doc.setDrawColor(...COLORS.border);
    doc.setLineWidth(0.5);
    doc.line(margin + 40, y, pageWidth - margin, y);
    y += 11;
  };

  const writeBullet = (text, { size = 9.5, color = COLORS.body, indent = 12, lineHeight = 13 } = {}) => {
    const safe = pdfSafeText(text);
    if (!safe.trim()) return;
    setFont(size, "normal", color);
    const lines = doc.splitTextToSize(safe, contentWidth - indent);
    ensureSpace(lineHeight * Math.min(lines.length, 2));
    doc.setFillColor(...COLORS.accent);
    if (typeof doc.circle === "function") {
      doc.circle(margin + 4, y - 3, 1.6, "F");
    }
    lines.forEach((line, idx) => {
      if (idx > 0) ensureSpace(lineHeight);
      doc.text(line, margin + indent, y);
      y += lineHeight;
    });
    y += 2;
  };

  const writeCheckbox = (checked, title, description = "") => {
    const safeTitle = pdfSafeText(title);
    const safeDesc = pdfSafeText(description);
    setFont(9.5, "bold", COLORS.ink);
    const titleLines = doc.splitTextToSize(safeTitle, contentWidth - 20);
    ensureSpace(14 * titleLines.length + (safeDesc ? 12 : 4));

    const boxSize = 8.5;
    const boxY = y - 7.5;
    doc.setDrawColor(...(checked ? COLORS.green : COLORS.border));
    doc.setLineWidth(0.9);
    if (checked) {
      doc.setFillColor(...COLORS.green);
      doc.rect(margin + 1, boxY, boxSize, boxSize, "FD");
      doc.setDrawColor(255, 255, 255);
      doc.setLineWidth(1.1);
      doc.line(margin + 2.8, boxY + 4.3, margin + 4.5, boxY + 6.2);
      doc.line(margin + 4.5, boxY + 6.2, margin + 7.8, boxY + 2.5);
    } else {
      doc.rect(margin + 1, boxY, boxSize, boxSize, "D");
    }

    titleLines.forEach((line, idx) => {
      if (idx > 0) ensureSpace(13);
      doc.text(line, margin + 17, y);
      y += 13;
    });

    if (
      safeDesc &&
      safeDesc.replace(/\.$/, "").trim().toLowerCase() !==
        safeTitle.replace(/\.$/, "").trim().toLowerCase()
    ) {
      writeText(safeDesc, { size: 8.8, color: COLORS.muted, lineHeight: 12, indent: 17 });
    }
    y += 3;
  };

  const writeKeyValueRow = (label, value, { valueColor = COLORS.body } = {}) => {
    const labelCol = 148;
    const valCol = contentWidth - labelCol - 12;
    const safeLabel = pdfSafeText(label);
    const safeVal = pdfSafeText(value || UNRESOLVED_TEXT);
    setFont(9, "bold", COLORS.ink);
    const labelLines = doc.splitTextToSize(safeLabel, labelCol);
    setFont(9, "normal", valueColor);
    const valLines = doc.splitTextToSize(safeVal, valCol);
    const rowH = Math.max(labelLines.length, valLines.length) * 12.5 + 8;

    ensureSpace(rowH);
    doc.setDrawColor(226, 232, 240);
    doc.setLineWidth(0.5);
    if (typeof doc.rect === "function") {
      doc.setFillColor(...COLORS.surface);
      doc.rect(margin, y - 10, labelCol + 4, rowH, "F");
    }
    setFont(9, "bold", COLORS.ink);
    labelLines.forEach((line, idx) => doc.text(line, margin + 6, y + idx * 12.5));
    setFont(9, "normal", valueColor);
    valLines.forEach((line, idx) => doc.text(line, margin + labelCol + 12, y + idx * 12.5));
    y += rowH - 2;
    doc.line(margin, y - 4, pageWidth - margin, y - 4);
    y += 6;
  };

  // -------------------------------------------------------------------------
  // Crisp white editorial header matching the supplied BR briefcase monogram
  // -------------------------------------------------------------------------
  const logoDrawH = 26;
  const logoDrawW = logoDrawH * (BR_LOGO_WIDTH / BR_LOGO_HEIGHT);
  if (typeof doc.addImage === "function") {
    doc.addImage(BR_LOGO_PDF_DATA_URL, "PNG", margin, 26, logoDrawW, logoDrawH);
  }
  setFont(12, "bold", COLORS.ink);
  doc.text("BriefReady", margin + logoDrawW + 8, 42);
  setFont(8, "bold", COLORS.accent);
  const docTag = isDetailed ? "DETAILED ANALYSIS REPORT" : "CLIENT-READY PROJECT BRIEF";
  const tagW = typeof doc.getTextWidth === "function" ? doc.getTextWidth(docTag) : 120;
  doc.text(docTag, pageWidth - margin - tagW, 42);

  doc.setDrawColor(...COLORS.accent);
  doc.setLineWidth(1.5);
  doc.line(margin, 60, margin + 52, 60);
  doc.setDrawColor(...COLORS.border);
  doc.setLineWidth(0.6);
  doc.line(margin + 52, 60, pageWidth - margin, 60);

  setFont(19, "bold", COLORS.ink);
  const titleLines = doc.splitTextToSize(projectTitle, contentWidth);
  doc.text(titleLines[0] || "Project Brief", margin, 84);

  const metaLine = [];
  if (Array.isArray(analysis.project_types) && analysis.project_types.length > 0) {
    metaLine.push(analysis.project_types.join(" & "));
  }
  if (!isDetailed) {
    metaLine.push("Status: Awaiting client confirmation");
  } else if (analysis.readiness) {
    metaLine.push(`Completeness: ${Math.round(analysis.readiness.score)}% (${analysis.readiness.level})`);
  }
  metaLine.push(new Date().toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }));
  setFont(8.8, "normal", COLORS.muted);
  doc.text(pdfSafeText(metaLine.join("  ·  ")), margin, 100);

  y = 114;

  if (analysis?.provenance?.manual_edits_present) {
    doc.setFillColor(...COLORS.accentSoft);
    doc.setDrawColor(...COLORS.border);
    doc.rect(margin, y - 10, contentWidth, 24, "FD");
    setFont(8.5, "italic", COLORS.accent);
    doc.text(
      "Note: Includes manual edits made during review. Original client wording remains unchanged.",
      margin + 8,
      y + 4
    );
    y += 20;
  }

  const brief = analysis.structured_brief || {};
  const deliverables = Array.isArray(analysis.confirmed_deliverables)
    ? analysis.confirmed_deliverables
    : [];
  const pending = Array.isArray(analysis.pending_decisions)
    ? analysis.pending_decisions
    : [];
  const questions = Array.isArray(analysis.prioritised_questions)
    ? analysis.prioritised_questions
    : [];
  const requirements = Array.isArray(analysis.requirements) ? analysis.requirements : [];

  const budgetCtx = getPartialContextForSection("budget", analysis);
  const timelineCtx = getPartialContextForSection("timeline", analysis);

  // -------------------------------------------------------------------------
  // Section 1: Project Overview & Scope
  // -------------------------------------------------------------------------
  writeHeading("Project Overview");
  const overviewVal =
    brief.objectives && brief.objectives.status !== UNRESOLVED_TEXT
      ? isDetailed ? brief.objectives.value : stripInternalIds(brief.objectives.value)
      : "To be confirmed based on the requested deliverables below.";
  writeText(overviewVal, { size: 9.5, color: COLORS.body, lineHeight: 14 });
  y += 4;

  // Confirmed client-stated requirements
  const confirmedReqs = requirements.filter((r) => r.status === "Confirmed");
  if (confirmedReqs.length > 0) {
    writeHeading("Confirmed Client-Stated Requirements");
    for (const req of confirmedReqs) {
      const desc = isDetailed
        ? `${getSectionLabel(req.category)}: ${req.description}`
        : stripInternalIds(req.description);
      writeBullet(desc);
    }
  }

  // Individual Deliverables Checklist
  writeHeading("Deliverables Checklist");
  if (deliverables.length === 0) {
    writeText("To be confirmed — no confirmed deliverables yet.", { size: 9.5, color: COLORS.muted });
  } else {
    const reviewedCount = deliverables.filter((d) => d.checked).length;
    writeText(`${reviewedCount} of ${deliverables.length} reviewed`, {
      size: 8.5,
      style: "italic",
      color: COLORS.muted,
      lineHeight: 12,
    });
    y += 3;
    for (const item of deliverables) {
      const title = isDetailed ? item.title : stripInternalIds(item.title);
      const desc = isDetailed ? item.description : stripInternalIds(item.description);
      writeCheckbox(Boolean(item.checked), title, desc);
    }
  }

  // Budget & Timeline + Key Terms Table
  writeHeading("Budget, Timeline & Project Terms");
  writeKeyValueRow("Budget", budgetCtx.summary);
  writeKeyValueRow("Timeline", timelineCtx.summary);
  for (const key of ["responsibilities", "dependencies", "constraints", "exclusions", "revision_limits", "acceptance_criteria"]) {
    const sec = brief[key];
    const value =
      sec && sec.status !== UNRESOLVED_TEXT
        ? isDetailed ? sec.value : stripInternalIds(sec.value)
        : UNRESOLVED_TEXT;
    const tag = isDetailed && isManuallyEdited(sec) ? " [Edited]" : "";
    writeKeyValueRow(`${getSectionLabel(key)}${tag}`, value, {
      valueColor: value === UNRESOLVED_TEXT ? COLORS.muted : COLORS.body,
    });
  }

  // Outstanding Decisions
  if (pending.length > 0) {
    writeHeading("Outstanding Decisions");
    for (const item of pending) {
      const title = isDetailed ? item.title : stripInternalIds(item.title);
      const reason = isDetailed ? item.reason : cleanClientReason(item.reason);
      writeBullet(`${title}: ${reason}`, { size: 9 });
    }
  }

  // Prioritised Clarification Questions
  const openQuestions = isDetailed ? questions : questions.filter((q) => q.status === "Open");
  writeHeading(isDetailed ? "Clarification Questions" : "Prioritised Clarification Questions");
  if (openQuestions.length === 0) {
    writeText("No open clarification questions.", { size: 9.5, color: COLORS.muted });
  } else {
    openQuestions.forEach((q, idx) => {
      const qTitle = isDetailed
        ? `${idx + 1}. [${q.priority}] (${q.status}) ${q.question}`
        : `${idx + 1}. ${stripInternalIds(q.question)}`;
      writeText(qTitle, { size: 9.5, style: "bold", color: COLORS.ink, lineHeight: 13 });
      const why = isDetailed ? q.reason : cleanClientReason(q.reason);
      if (why) {
        writeText(`Why this matters: ${why}`, {
          size: 8.4,
          color: COLORS.muted,
          lineHeight: 11.2,
          indent: 12,
        });
      }
      y += 2;
    });
  }

  // Written Scope Confirmation
  // In client-ready mode, use a compact spacing and keep each numbered subheading with its body
  // so the confirmation closes cleanly without an orphaned approval page.
  writeHeading("Written Scope Confirmation", 96);
  const confirmationText = formatScopeConfirmationText(analysis, clientLabel);
  const confirmLines = confirmationText.split("\n");
  for (let i = 0; i < confirmLines.length; i += 1) {
    const line = confirmLines[i].trim();
    if (!line) {
      y += 2.5;
      continue;
    }
    if (line.startsWith("CLIENT SCOPE CONFIRMATION")) {
      ensureSpace(40);
      writeText(line, { size: 9.2, style: "bold", color: COLORS.ink, lineHeight: 12.5 });
    } else if (/^\d+\.\s+/.test(line)) {
      // Keep numbered subheading attached to at least ~60pt of its body/approval lines.
      const needed = line.includes("Approval Request") ? 88 : 44;
      ensureSpace(needed);
      writeText(line, { size: 9, style: "bold", color: COLORS.ink, lineHeight: 12 });
    } else if (line.startsWith("- ")) {
      writeBullet(line.slice(2), { size: 8.6, lineHeight: 11.2 });
    } else {
      writeText(line, { size: 8.6, color: COLORS.body, lineHeight: 11.5 });
    }
  }

  // -------------------------------------------------------------------------
  // Detailed Analysis Report extras (strictly omitted in client-ready mode)
  // -------------------------------------------------------------------------
  if (isDetailed) {
    // Readiness & Breakdown
    if (analysis.readiness) {
      writeHeading("Readiness Assessment");
      writeText(
        `Requirement completeness score: ${analysis.readiness.score.toFixed(1)}% (${analysis.readiness.level})`,
        { size: 10, style: "bold", color: COLORS.ink }
      );
      if (analysis.readiness.reasoning) {
        writeText(analysis.readiness.reasoning, { size: 8.8, color: COLORS.muted, lineHeight: 12 });
      }
      y += 4;
      const applicableRows = (analysis.readiness.breakdown || []).filter((b) => b.applicable);
      for (const row of applicableRows) {
        writeKeyValueRow(
          row.label,
          `${Math.round(row.score)}%  (${row.confirmed_count} confirmed · ${row.unclear_count} unclear · ${row.missing_count} missing)`
        );
      }
    }

    // Blockers & Risks
    const blockers = Array.isArray(analysis.critical_blockers) ? analysis.critical_blockers : [];
    const risks = Array.isArray(analysis.risks) ? analysis.risks : [];
    if (blockers.length > 0) {
      writeHeading("Critical Blockers");
      for (const b of blockers) {
        writeBullet(`${b.id} [${getSectionLabel(b.category)}]: ${b.description} Impact: ${b.impact}`, { size: 9 });
      }
    }
    if (risks.length > 0) {
      writeHeading("Project Risks");
      for (const r of risks) {
        writeBullet(`${r.id} [${r.severity}]: ${r.description} Mitigation: ${r.mitigation}`, { size: 9 });
      }
    }

    // Keep "Original Client Request" heading attached to at least a few lines of source text.
    ensureSpace(80);
    writeHeading("Original Client Request & Supporting Evidence", 60);
    writeText(analysis.original_request_text || "", { size: 8.5, color: COLORS.body, lineHeight: 11.5 });
    y += 6;
    const groundedReqs = requirements.filter((r) => Array.isArray(r.evidence) && r.evidence.length > 0);
    if (groundedReqs.length > 0) {
      writeText(
        "Note: Source quote verification checks string presence only and does not prove semantic correctness.",
        { size: 8, style: "italic", color: COLORS.muted, lineHeight: 11 }
      );
      y += 3;
      for (const req of groundedReqs) {
        const qStatus = req.verification?.quote_matched_exactly ? "source quote verified" : "quote unverified";
        const sStatus = req.verification?.semantic_verified ? "interpretation reviewed" : "review interpretation";
        writeText(`${req.id} [${req.status}] (${getSectionLabel(req.category)}) - ${qStatus}; ${sStatus}`, {
          size: 8.5,
          style: "bold",
          color: COLORS.ink,
          lineHeight: 11.5,
        });
        for (const ev of req.evidence) {
          const loc = ev.line_number ? `Line ${ev.line_number} [${ev.start_char}-${ev.end_char}]` : `[${ev.start_char}-${ev.end_char}]`;
          writeText(`${loc}: "${ev.quote}"`, { size: 8.2, color: COLORS.muted, lineHeight: 11, indent: 10 });
        }
        y += 2;
      }
    }

    // Technical Provenance
    const prov = analysis.provenance || {};
    if (prov.analysis_id || prov.original_request_sha256 || (prov.edit_history || []).length > 0) {
      writeHeading("Technical Provenance");
      if (prov.analysis_id) writeText(`Analysis ID: ${prov.analysis_id}`, { size: 8, color: COLORS.muted, lineHeight: 11 });
      if (prov.model_version) writeText(`Model: ${prov.model_version}`, { size: 8, color: COLORS.muted, lineHeight: 11 });
      if (prov.original_request_sha256) {
        writeText(`Original Request SHA-256: ${prov.original_request_sha256}`, {
          size: 7.5,
          color: COLORS.muted,
          lineHeight: 10.5,
        });
      }
      for (const entry of prov.edit_history || []) {
        writeBullet(`${entry.edit_id} | ${entry.target_path} | by ${entry.edited_by} at ${entry.edited_at}`, {
          size: 8,
          lineHeight: 11,
        });
      }
    }
  }

  // -------------------------------------------------------------------------
  // Running headers & footers with accurate "Page X of Y"
  // -------------------------------------------------------------------------
  const totalPages =
    typeof doc.getNumberOfPages === "function"
      ? doc.getNumberOfPages()
      : (doc.internal?.pages?.length || 1) - (doc.internal?.pages?.[0] === undefined ? 1 : 0);

  for (let p = 1; p <= totalPages; p += 1) {
    if (typeof doc.setPage === "function") {
      doc.setPage(p);
    }
    if (p > 1) {
      setFont(7.8, "normal", COLORS.muted);
      doc.text(projectTitle, margin, 26);
      doc.setDrawColor(...COLORS.border);
      doc.setLineWidth(0.4);
      doc.line(margin, 32, pageWidth - margin, 32);
    }
    doc.setDrawColor(...COLORS.border);
    doc.setLineWidth(0.4);
    doc.line(margin, pageHeight - 32, pageWidth - margin, pageHeight - 32);
    setFont(7.8, "normal", COLORS.muted);
    doc.text(
      isDetailed ? "BriefReady - Detailed Analysis Report" : "BriefReady - Client-Ready Project Brief",
      margin,
      pageHeight - 20
    );
    const pageLabel = `Page ${p} of ${totalPages}`;
    const labelW = typeof doc.getTextWidth === "function" ? doc.getTextWidth(pageLabel) : 48;
    doc.text(pageLabel, pageWidth - margin - labelW, pageHeight - 20);
  }

  return doc;
}

/**
 * Generate and trigger browser download of the project brief PDF.
 */
export function exportBriefToPdf(analysis, options = {}) {
  const mode = options.mode === "detailed" ? "detailed" : "client";
  const { filename = buildPdfFilename(analysis, "briefready-brief", mode), jsPDFClass = jsPDF, clientLabel = "" } = options;
  const doc = buildBriefPdfDocument(analysis, { jsPDFClass, mode, clientLabel });
  doc.save(filename);
  return { ok: true, filename, mode };
}
