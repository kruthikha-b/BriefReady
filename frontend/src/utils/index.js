/**
 * Shared frontend utilities (Owner: Sulakshana).
 */

export {
  BRIEF_SECTION_LABELS,
  BRIEF_SECTION_ORDER,
  UNRESOLVED_TEXT,
  buildWrittenScopeConfirmationDraft,
  cleanClientReason,
  deriveProjectTitle,
  formatBriefSectionText,
  formatCompleteBriefText,
  formatDeliverablesChecklistText,
  formatPendingDecisionsText,
  formatQuestionText,
  formatQuestionsListText,
  formatScopeConfirmationText,
  getDisplayMissingExplanation,
  getPartialContextForSection,
  getSectionLabel,
  isManuallyEdited,
  stripInternalIds,
} from "./briefFormatters.js";

export {
  copyAllQuestions,
  copyBriefSection,
  copyCompleteBrief,
  copyQuestion,
  copyScopeConfirmation,
  copyTextToClipboard,
} from "./clipboard.js";

export {
  buildTextSegments,
  computeLineNumber,
  verifyQuoteOffset,
} from "./evidence.js";

export {
  buildBriefPdfDocument,
  buildPdfFilename,
  exportBriefToPdf,
} from "./exportPdf.js";
