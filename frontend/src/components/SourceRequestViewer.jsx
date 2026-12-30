import { useEffect, useMemo, useRef } from "react";
import { LockIcon, XIcon } from "./Icons.jsx";
import { formatCategoryLabel } from "./StatusBadge.jsx";

/**
 * Build a code-point-index -> UTF-16-offset lookup table so Python character
 * offsets (Unicode code points) map accurately to JavaScript string slices,
 * even when text contains emojis or other astral-plane characters.
 */
function buildCodePointIndex(text) {
  const cpToUtf16 = [0];
  let utf16Pos = 0;
  for (const ch of text) {
    utf16Pos += ch.length;
    cpToUtf16.push(utf16Pos);
  }
  return {
    cpLength: cpToUtf16.length - 1,
    sliceByCodePoints(start, end) {
      const safeStart = Math.max(0, Math.min(start, cpToUtf16.length - 1));
      const safeEnd = Math.max(safeStart, Math.min(end, cpToUtf16.length - 1));
      return text.slice(cpToUtf16[safeStart], cpToUtf16[safeEnd]);
    },
    getLineStartOffsets() {
      const lines = [];
      let lineStart = 0;
      let lineNumber = 1;
      let cpIndex = 0;
      for (const ch of text) {
        if (ch === "\n") {
          lines.push({ lineNumber, start: lineStart, end: cpIndex });
          lineNumber += 1;
          lineStart = cpIndex + 1;
        }
        cpIndex += 1;
      }
      lines.push({ lineNumber, start: lineStart, end: cpIndex });
      return lines;
    },
  };
}

/**
 * Resolve spans for a single line by splitting on highlight boundaries so
 * overlapping evidence (e.g., repeated quotes or contradiction overlaps) renders
 * cleanly without duplicating or dropping source text.
 */
function buildLineSegments(lineStart, lineEnd, spans, sliceByCodePoints) {
  const active = spans.filter((s) => s.end > lineStart && s.start < lineEnd);
  if (active.length === 0) {
    return [{ text: sliceByCodePoints(lineStart, lineEnd), kind: "plain" }];
  }

  const points = new Set([lineStart, lineEnd]);
  for (const span of active) {
    points.add(Math.max(lineStart, span.start));
    points.add(Math.min(lineEnd, span.end));
  }
  const sorted = Array.from(points).sort((a, b) => a - b);

  const segments = [];
  for (let i = 0; i < sorted.length - 1; i += 1) {
    const segStart = sorted[i];
    const segEnd = sorted[i + 1];
    if (segEnd <= segStart) continue;

    const covering = active.filter((s) => s.start <= segStart && s.end >= segEnd);
    if (covering.length === 0) {
      segments.push({ text: sliceByCodePoints(segStart, segEnd), kind: "plain" });
      continue;
    }

    // Priority: exact selected quote > contradiction > other selected req quotes
    const best = covering.reduce((prev, curr) =>
      curr.priority > prev.priority ? curr : prev
    );
    segments.push({
      text: sliceByCodePoints(segStart, segEnd),
      kind: best.kind,
      label: best.label,
      isFirstInFocus:
        best.isFocus && segStart === Math.max(lineStart, best.start),
      spanId: best.id,
    });
  }

  return segments;
}

const MARK_STYLES = {
  focus:
    "rounded-sm bg-indigo-200/90 text-slate-950 ring-1 ring-indigo-500/70 px-0.5 -mx-0.5",
  selected:
    "rounded-sm bg-indigo-100 text-slate-900 border-b-2 border-indigo-400",
  contradiction:
    "rounded-sm bg-rose-100 text-rose-950 ring-1 ring-rose-400/80 px-0.5 -mx-0.5",
  contradictionSoft:
    "rounded-sm bg-rose-50 text-slate-900 border-b-2 border-rose-300",
};

/**
 * Immutable original client request viewer with Unicode-safe offset
 * highlighting and repeated-quote disambiguation (Owner: Durga).
 */
export default function SourceRequestViewer({
  originalText,
  activeSelection,
  requirements,
  contradictions,
  onClearSelection,
  onCloseMobile,
}) {
  const firstMarkRef = useRef(null);
  const index = useMemo(() => buildCodePointIndex(originalText), [originalText]);
  const lines = useMemo(() => index.getLineStartOffsets(), [index]);

  const { spans, invalidQuoteCount, activeSummary } = useMemo(() => {
    const collected = [];
    let invalid = 0;
    let summary = null;

    const addSpan = (ev, opts) => {
      if (
        !ev ||
        typeof ev.start_char !== "number" ||
        typeof ev.end_char !== "number" ||
        ev.start_char < 0 ||
        ev.end_char <= ev.start_char ||
        ev.end_char > index.cpLength
      ) {
        invalid += 1;
        return false;
      }
      collected.push({
        id: opts.id,
        start: ev.start_char,
        end: ev.end_char,
        kind: opts.kind,
        priority: opts.priority,
        label: opts.label,
        isFocus: Boolean(opts.isFocus),
      });
      return true;
    };

    if (activeSelection?.type === "requirement") {
      const req = requirements.find((r) => r.id === activeSelection.id);
      if (req) {
        const focusIdx =
          typeof activeSelection.quoteIndex === "number"
            ? activeSelection.quoteIndex
            : null;
        req.evidence.forEach((ev, idx) => {
          const isExactFocus = focusIdx === null ? idx === 0 : idx === focusIdx;
          addSpan(ev, {
            id: `${req.id}-${idx}-${ev.start_char}-${ev.end_char}`,
            kind: isExactFocus ? "focus" : "selected",
            priority: isExactFocus ? 3 : 2,
            label: `${req.id} (${formatCategoryLabel(req.category)})`,
            isFocus: isExactFocus,
          });
        });
        summary = {
          badge: req.id,
          title: formatCategoryLabel(req.category),
          count: req.evidence.length,
          tone: "indigo",
          spanHint:
            focusIdx !== null && req.evidence[focusIdx]
              ? `chars ${req.evidence[focusIdx].start_char}–${req.evidence[focusIdx].end_char}`
              : null,
        };
      }
    } else if (activeSelection?.type === "contradiction") {
      const con = contradictions.find((c) => c.id === activeSelection.id);
      if (con) {
        const focusIdx =
          typeof activeSelection.quoteIndex === "number"
            ? activeSelection.quoteIndex
            : null;
        con.evidence.forEach((ev, idx) => {
          const isExactFocus = focusIdx === null ? idx === 0 : idx === focusIdx;
          addSpan(ev, {
            id: `${con.id}-${idx}-${ev.start_char}-${ev.end_char}`,
            kind: "contradiction",
            priority: isExactFocus ? 4 : 3,
            label: `${con.id} — Conflicting statement`,
            isFocus: isExactFocus,
          });
        });
        summary = {
          badge: con.id,
          title: "Conflicting statements",
          count: con.evidence.length,
          tone: "rose",
          spanHint: null,
        };
      }
    } else {
      // Passive subtle cue for contradiction spans so conflicts are easy to notice
      contradictions.forEach((con) => {
        con.evidence.forEach((ev, idx) => {
          addSpan(ev, {
            id: `passive-${con.id}-${idx}-${ev.start_char}-${ev.end_char}`,
            kind: "contradictionSoft",
            priority: 1,
            label: `${con.id} — Contradiction`,
            isFocus: false,
          });
        });
      });
    }

    return { spans: collected, invalidQuoteCount: invalid, activeSummary: summary };
  }, [activeSelection, requirements, contradictions, index]);

  useEffect(() => {
    if (activeSelection && firstMarkRef.current) {
      firstMarkRef.current.scrollIntoView({
        behavior: "smooth",
        block: "center",
      });
    }
  }, [activeSelection]);

  let refAssigned = false;

  return (
    <section
      aria-label="Original client request"
      className="flex h-full min-h-0 flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
    >
      {/* Header */}
      <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-4 py-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-900">
              Original Client Request
            </h2>
            <span className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
              <LockIcon className="h-2.5 w-2.5" />
              Immutable
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            Select any requirement quote or contradiction to highlight its exact
            source span.
          </p>
        </div>

        {onCloseMobile && (
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close source viewer"
            className="rounded-md p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 lg:hidden"
          >
            <XIcon className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Active highlight bar */}
      {activeSummary && (
        <div
          className={`flex items-center justify-between gap-2 border-b px-4 py-2 text-xs ${
            activeSummary.tone === "rose"
              ? "border-rose-200 bg-rose-50 text-rose-900"
              : "border-indigo-200 bg-indigo-50 text-indigo-900"
          }`}
        >
          <div className="min-w-0 truncate">
            <span className="font-semibold">{activeSummary.badge}</span>{" "}
            <span>{activeSummary.title}</span>
            <span className="opacity-75">
              {" "}
              · {activeSummary.count}{" "}
              {activeSummary.count === 1 ? "quote" : "quotes"}
              {activeSummary.spanHint ? ` · ${activeSummary.spanHint}` : ""}
            </span>
          </div>
          <button
            type="button"
            onClick={onClearSelection}
            className="shrink-0 font-medium underline underline-offset-2 hover:opacity-80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            Clear
          </button>
        </div>
      )}

      {invalidQuoteCount > 0 && (
        <div className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900">
          {invalidQuoteCount} quote{" "}
          {invalidQuoteCount === 1 ? "offset falls" : "offsets fall"} outside
          the source text range and could not be highlighted.
        </div>
      )}

      {/* Verbatim numbered lines */}
      <div className="min-h-0 flex-1 overflow-y-auto px-2 py-3 font-mono text-[13px] leading-6 text-slate-800">
        {lines.map((line) => {
          const segments = buildLineSegments(
            line.start,
            line.end,
            spans,
            index.sliceByCodePoints
          );
          const isEmptyLine = line.start === line.end;

          return (
            <div
              key={line.lineNumber}
              className="group flex gap-3 rounded px-2 py-0.5 hover:bg-slate-50/90"
            >
              <span
                className="w-6 shrink-0 select-none text-right text-xs leading-6 text-slate-400 tabular-nums"
                aria-hidden="true"
              >
                {line.lineNumber}
              </span>
              <p className="min-w-0 flex-1 whitespace-pre-wrap break-words font-sans text-[13.5px] leading-6 text-slate-800">
                {isEmptyLine ? (
                  <span className="select-none text-transparent"> </span>
                ) : (
                  segments.map((seg, idx) => {
                    if (seg.kind === "plain") {
                      return <span key={idx}>{seg.text}</span>;
                    }
                    const attachRef = seg.isFirstInFocus && !refAssigned;
                    if (attachRef) refAssigned = true;
                    return (
                      <mark
                        key={`${seg.spanId}-${idx}`}
                        ref={attachRef ? firstMarkRef : undefined}
                        title={seg.label}
                        className={MARK_STYLES[seg.kind] || MARK_STYLES.selected}
                      >
                        {seg.text}
                      </mark>
                    );
                  })
                )}
              </p>
            </div>
          );
        })}
      </div>

      {/* Legend & metadata footer */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-slate-50/70 px-4 py-2.5 text-[11px] text-slate-600">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span
              className="h-2.5 w-2.5 rounded-sm border border-indigo-400 bg-indigo-200"
              aria-hidden="true"
            />
            Selected quote
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span
              className="h-2.5 w-2.5 rounded-sm border border-rose-400 bg-rose-100"
              aria-hidden="true"
            />
            Contradiction
          </span>
        </div>
        <span className="tabular-nums text-slate-500">
          {lines.length} {lines.length === 1 ? "line" : "lines"} ·{" "}
          {index.cpLength.toLocaleString()} chars
        </span>
      </div>
    </section>
  );
}
