/**
 * Source evidence offset verification and segmentation helpers (Owner: Sulakshana).
 *
 * Reminder: exact quotation matching verifies string presence ONLY and is NOT
 * proof of semantic correctness (quote_matched_exactly !== semantic_verified).
 */

export function verifyQuoteOffset(originalText, evidenceQuote) {
  if (typeof originalText !== "string" || !evidenceQuote) {
    return { valid: false, exactMatch: false, slice: "" };
  }
  const { quote, start_char: start, end_char: end } = evidenceQuote;
  if (
    !Number.isInteger(start) ||
    !Number.isInteger(end) ||
    start < 0 ||
    end <= start ||
    end > originalText.length
  ) {
    return { valid: false, exactMatch: false, slice: "" };
  }
  const slice = originalText.slice(start, end);
  return { valid: true, exactMatch: slice === quote, slice };
}

export function computeLineNumber(originalText, charIndex) {
  if (typeof originalText !== "string" || charIndex < 0) return 1;
  let line = 1;
  const limit = Math.min(charIndex, originalText.length);
  for (let i = 0; i < limit; i += 1) {
    if (originalText[i] === "\n") line += 1;
  }
  return line;
}

/**
 * Split immutable original request text into ordered plain & highlighted spans.
 * Overlapping highlights are resolved deterministically (earlier start, longer span).
 */
export function buildTextSegments(originalText, highlights = []) {
  if (typeof originalText !== "string" || !originalText.length) {
    return [];
  }

  const valid = highlights
    .filter(
      (h) =>
        h &&
        Number.isInteger(h.start_char) &&
        Number.isInteger(h.end_char) &&
        h.start_char >= 0 &&
        h.end_char > h.start_char &&
        h.end_char <= originalText.length
    )
    .sort((a, b) => a.start_char - b.start_char || b.end_char - a.end_char);

  const segments = [];
  let cursor = 0;

  for (const item of valid) {
    if (item.start_char < cursor) continue;
    if (item.start_char > cursor) {
      segments.push({
        type: "plain",
        text: originalText.slice(cursor, item.start_char),
        start_char: cursor,
        end_char: item.start_char,
      });
    }
    segments.push({
      type: "highlight",
      text: originalText.slice(item.start_char, item.end_char),
      start_char: item.start_char,
      end_char: item.end_char,
      meta: item,
    });
    cursor = item.end_char;
  }

  if (cursor < originalText.length) {
    segments.push({
      type: "plain",
      text: originalText.slice(cursor),
      start_char: cursor,
      end_char: originalText.length,
    });
  }

  return segments;
}
