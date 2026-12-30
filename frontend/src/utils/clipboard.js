/**
 * Clipboard copy helpers for sections, questions, scope confirmation, and full brief.
 * Owner: Sulakshana.
 */

import {
  formatBriefSectionText,
  formatCompleteBriefText,
  formatQuestionsListText,
  formatQuestionText,
  formatScopeConfirmationText,
} from "./briefFormatters.js";

/**
 * Copy plain text to the clipboard with a safe fallback for older/restricted contexts.
 */
export async function copyTextToClipboard(text) {
  const payload = String(text ?? "");

  if (
    typeof navigator !== "undefined" &&
    navigator.clipboard &&
    typeof navigator.clipboard.writeText === "function"
  ) {
    try {
      await navigator.clipboard.writeText(payload);
      return { ok: true, text: payload };
    } catch {
      // Fall through to legacy execCommand fallback if available.
    }
  }

  if (typeof document !== "undefined" && typeof document.createElement === "function") {
    try {
      const textarea = document.createElement("textarea");
      textarea.value = payload;
      textarea.setAttribute("readonly", "");
      textarea.style.position = "fixed";
      textarea.style.opacity = "0";
      textarea.style.pointerEvents = "none";
      document.body.appendChild(textarea);
      textarea.select();
      const succeeded =
        typeof document.execCommand === "function" && document.execCommand("copy");
      document.body.removeChild(textarea);
      if (succeeded) {
        return { ok: true, text: payload };
      }
    } catch {
      // Return structured failure below.
    }
  }

  return {
    ok: false,
    text: payload,
    error: "Clipboard access is unavailable in this browser context.",
  };
}

export function copyBriefSection(sectionKey, section, options = {}) {
  return copyTextToClipboard(formatBriefSectionText(sectionKey, section, options));
}

export function copyQuestion(question, index = null, options = {}) {
  return copyTextToClipboard(formatQuestionText(question, index, options));
}

export function copyAllQuestions(questions, options = {}) {
  return copyTextToClipboard(formatQuestionsListText(questions, options));
}

export function copyScopeConfirmation(analysis) {
  return copyTextToClipboard(formatScopeConfirmationText(analysis));
}

export function copyCompleteBrief(analysis) {
  return copyTextToClipboard(formatCompleteBriefText(analysis));
}
