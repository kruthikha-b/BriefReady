import { useEffect, useMemo, useRef, useState } from "react";
import CopyButton from "./CopyButton.jsx";
import {
  AlertTriangleIcon,
  CheckCircleIcon,
  CheckIcon,
  DownloadIcon,
  EditIcon,
  HistoryIcon,
  InfoIcon,
  ShieldCheckIcon,
  SpinnerIcon,
} from "./Icons.jsx";
import { EmptyState } from "./StateBanner.jsx";
import StatusBadge, { formatCategoryLabel } from "./StatusBadge.jsx";

const UNRESOLVED_TEXT = "To be confirmed";

const SECTION_GROUPS = [
  {
    id: "overview",
    title: "Overview & Scope",
    keys: ["objectives", "scope", "features", "constraints"],
  },
  {
    id: "commercial",
    title: "Commercial & Schedule",
    keys: ["budget", "timeline", "exclusions", "revision_limits"],
  },
  {
    id: "delivery",
    title: "Delivery, Acceptance & Sign-Off",
    keys: [
      "responsibilities",
      "dependencies",
      "acceptance_criteria",
      "written_scope_confirmation",
    ],
  },
];

const ALL_SECTION_KEYS = SECTION_GROUPS.flatMap((g) => g.keys);

function formatTimestamp(iso) {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function buildCompleteBriefText({
  structuredBrief,
  confirmedDeliverables,
  pendingDecisions,
  questions,
}) {
  const lines = ["# BriefReady — Project Brief", ""];

  for (const group of SECTION_GROUPS) {
    lines.push(`## ${group.title}`);
    for (const key of group.keys) {
      const section = structuredBrief[key];
      if (!section) continue;
      const sourceTag =
        section.edit_provenance?.source === "manual_edit"
          ? "Manual edit"
          : "Source-extracted";
      lines.push(
        `### ${formatCategoryLabel(key)} (${section.status} · ${sourceTag})`
      );
      lines.push(section.value);
      lines.push("");
    }
  }

  lines.push("## Confirmed Deliverables");
  if (confirmedDeliverables.length === 0) {
    lines.push("- None confirmed yet.");
  } else {
    for (const item of confirmedDeliverables) {
      lines.push(
        `- [${item.checked ? "x" : " "}] ${item.title}: ${item.description} (${item.requirement_ids.join(", ")})`
      );
    }
  }
  lines.push("");

  lines.push("## Pending Decisions");
  if (pendingDecisions.length === 0) {
    lines.push("- None pending.");
  } else {
    for (const item of pendingDecisions) {
      lines.push(
        `- [${item.status}] ${item.title} (${formatCategoryLabel(item.category)}): ${item.reason}`
      );
    }
  }
  lines.push("");

  const openQuestions = questions.filter((q) => q.status === "Open");
  if (openQuestions.length > 0) {
    lines.push("## Open Clarification Questions");
    for (const q of openQuestions) {
      lines.push(`- [${q.priority}] ${q.id}: ${q.question}`);
    }
  }

  return lines.join("\n").trim();
}

/**
 * Structured 12-section editable brief, confirmed deliverables checklist,
 * pending decisions, provenance tracking, and export controls (Owner: Durga).
 */
export default function BriefEditorTab({
  structuredBrief,
  confirmedDeliverables,
  pendingDecisions,
  requirements,
  questions,
  provenance,
  onUpdateBriefSection,
  onToggleDeliverable,
  onCopy,
  onExportPdf,
  onJumpToQuestion,
  onJumpToRequirement,
}) {
  const [editingKey, setEditingKey] = useState(null);
  const [draftValue, setDraftValue] = useState("");
  const [draftStatus, setDraftStatus] = useState("Partial");
  const [draftNote, setDraftNote] = useState("");
  const [draftError, setDraftError] = useState("");
  const [historyOpen, setHistoryOpen] = useState(false);
  const [pdfStatus, setPdfStatus] = useState("idle"); // idle | exporting | success | error
  const [pdfMessage, setPdfMessage] = useState("");
  const pdfTimerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (pdfTimerRef.current) clearTimeout(pdfTimerRef.current);
    };
  }, []);

  async function handleExportPdfClick() {
    if (!onExportPdf || pdfStatus === "exporting") return;
    if (pdfTimerRef.current) {
      clearTimeout(pdfTimerRef.current);
      pdfTimerRef.current = null;
    }

    setPdfStatus("exporting");
    setPdfMessage("");

    // Yield one tick so React renders the loading indicator before synchronous jsPDF work.
    await new Promise((resolve) => setTimeout(resolve, 0));

    try {
      const result = await Promise.resolve(onExportPdf());
      if (result && result.ok === false) {
        throw new Error(result.error || "Failed to generate PDF.");
      }
      const exportedName = result?.filename || "project brief PDF";
      setPdfStatus("success");
      setPdfMessage(`Exported ${exportedName}`);
      pdfTimerRef.current = setTimeout(() => {
        setPdfStatus("idle");
        setPdfMessage("");
      }, 4000);
    } catch (error) {
      setPdfStatus("error");
      setPdfMessage(
        error?.message || "Unable to export PDF. Please try again."
      );
    }
  }

  const confirmedRequirements = useMemo(
    () => requirements.filter((r) => r.status === "Confirmed"),
    [requirements]
  );

  const completeBriefText = useMemo(
    () =>
      buildCompleteBriefText({
        structuredBrief,
        confirmedDeliverables,
        pendingDecisions,
        questions,
      }),
    [structuredBrief, confirmedDeliverables, pendingDecisions, questions]
  );

  const sectionStats = useMemo(() => {
    const stats = { confirmed: 0, partial: 0, tbc: 0, manual: 0 };
    for (const key of ALL_SECTION_KEYS) {
      const s = structuredBrief[key];
      if (!s) continue;
      if (s.status === "Confirmed") stats.confirmed += 1;
      else if (s.status === "Partial") stats.partial += 1;
      else stats.tbc += 1;
      if (s.edit_provenance?.source === "manual_edit") stats.manual += 1;
    }
    return stats;
  }, [structuredBrief]);

  function startEdit(key) {
    const section = structuredBrief[key];
    if (!section) return;
    setEditingKey(key);
    setDraftValue(
      section.status === UNRESOLVED_TEXT ? "" : section.value
    );
    // Do NOT automatically mark manually edited sections as Confirmed.
    setDraftStatus(
      section.status === "Confirmed" ? "Confirmed" : "Partial"
    );
    setDraftNote("");
    setDraftError("");
  }

  function cancelEdit() {
    setEditingKey(null);
    setDraftValue("");
    setDraftNote("");
    setDraftError("");
  }

  function saveEdit(key) {
    if (draftStatus === UNRESOLVED_TEXT) {
      onUpdateBriefSection(key, {
        value: UNRESOLVED_TEXT,
        status: UNRESOLVED_TEXT,
        note: draftNote.trim() || "Marked unresolved pending client confirmation.",
      });
      setEditingKey(null);
      setDraftError("");
      return;
    }

    const trimmed = draftValue.trim();
    if (!trimmed) {
      setDraftError(
        `Enter section text or set status to "${UNRESOLVED_TEXT}".`
      );
      return;
    }
    if (trimmed === UNRESOLVED_TEXT) {
      setDraftError(
        `To leave this unresolved, switch status to "${UNRESOLVED_TEXT}".`
      );
      return;
    }

    onUpdateBriefSection(key, {
      value: trimmed,
      status: draftStatus,
      note: draftNote.trim() || null,
    });
    setEditingKey(null);
    setDraftError("");
  }

  const signOffSection = structuredBrief.written_scope_confirmation;

  return (
    <div className="space-y-6">
      {/* Toolbar & Export Actions */}
      <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
          <span>
            <strong className="font-semibold text-emerald-700 tabular-nums">
              {sectionStats.confirmed}
            </strong>{" "}
            Confirmed
          </span>
          <span>
            <strong className="font-semibold text-amber-700 tabular-nums">
              {sectionStats.partial}
            </strong>{" "}
            Partial
          </span>
          <span>
            <strong className="font-semibold text-slate-800 tabular-nums">
              {sectionStats.tbc}
            </strong>{" "}
            To be confirmed
          </span>
          <span>
            <strong className="font-semibold text-indigo-700 tabular-nums">
              {sectionStats.manual}
            </strong>{" "}
            Manual {sectionStats.manual === 1 ? "edit" : "edits"}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <CopyButton
            text={completeBriefText}
            onCopy={onCopy}
            variant="primary"
            label="Copy full brief"
            copiedLabel="Brief copied"
          />

          <button
            type="button"
            disabled={!onExportPdf || pdfStatus === "exporting"}
            aria-busy={pdfStatus === "exporting"}
            onClick={handleExportPdfClick}
            title={
              onExportPdf
                ? "Export edited brief, deliverables, pending decisions, acceptance criteria, and provenance to PDF"
                : "PDF export is currently unavailable."
            }
            className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
              pdfStatus === "success"
                ? "border-emerald-300 bg-emerald-50 text-emerald-800"
                : pdfStatus === "error"
                ? "border-rose-300 bg-rose-50 text-rose-800 hover:bg-rose-100"
                : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
            }`}
          >
            {pdfStatus === "exporting" ? (
              <SpinnerIcon className="h-3.5 w-3.5" />
            ) : pdfStatus === "success" ? (
              <CheckIcon className="h-3.5 w-3.5" />
            ) : pdfStatus === "error" ? (
              <AlertTriangleIcon className="h-3.5 w-3.5" />
            ) : (
              <DownloadIcon className="h-3.5 w-3.5" />
            )}
            <span>
              {pdfStatus === "exporting"
                ? "Exporting PDF…"
                : pdfStatus === "success"
                ? "PDF exported"
                : pdfStatus === "error"
                ? "Retry PDF export"
                : "Export PDF"}
            </span>
          </button>
        </div>
      </div>

      {/* PDF export status / error feedback */}
      {pdfStatus === "success" && pdfMessage && (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs font-medium text-emerald-800"
        >
          <CheckIcon className="h-3.5 w-3.5 shrink-0" />
          <span>{pdfMessage}</span>
        </div>
      )}
      {pdfStatus === "error" && pdfMessage && (
        <div
          role="alert"
          className="flex items-center justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-medium text-rose-800"
        >
          <div className="flex items-center gap-2">
            <AlertTriangleIcon className="h-3.5 w-3.5 shrink-0" />
            <span>{pdfMessage}</span>
          </div>
          <button
            type="button"
            onClick={() => {
              setPdfStatus("idle");
              setPdfMessage("");
            }}
            className="text-rose-700 underline hover:text-rose-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Provenance legend */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600">
        <div className="flex flex-wrap items-center gap-2">
          <InfoIcon className="h-3.5 w-3.5 shrink-0 text-indigo-600" />
          <span>Provenance tags:</span>
          <StatusBadge value="ai_extracted" size="xs" />
          <StatusBadge value="manual_edit" size="xs" />
          <span className="text-slate-500">
            Manual edits never alter the original client request.
          </span>
        </div>
        <button
          type="button"
          onClick={() => setHistoryOpen((prev) => !prev)}
          aria-expanded={historyOpen}
          className="inline-flex items-center gap-1 font-medium text-indigo-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
        >
          <HistoryIcon className="h-3.5 w-3.5" />
          <span>
            Edit history ({provenance.edit_history.length})
          </span>
        </button>
      </div>

      {/* Expandable Edit History */}
      {historyOpen && (
        <section
          aria-label="Edit history"
          className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-4"
        >
          <h3 className="text-xs font-semibold uppercase tracking-wide text-indigo-900">
            Manual Edit Audit Log
          </h3>
          {provenance.edit_history.length === 0 ? (
            <p className="mt-2 text-xs text-slate-600">
              No manual edits recorded yet.
            </p>
          ) : (
            <ul className="mt-3 space-y-2.5">
              {provenance.edit_history.map((entry) => (
                <li
                  key={entry.edit_id}
                  className="rounded-lg border border-indigo-200/80 bg-white p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono font-semibold text-indigo-800">
                        {entry.edit_id}
                      </span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700">
                        {entry.target_path}
                      </span>
                    </div>
                    <span className="text-slate-500">
                      {entry.edited_by} · {formatTimestamp(entry.edited_at)}
                    </span>
                  </div>
                  <div className="mt-2 grid gap-2 sm:grid-cols-2">
                    <div className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5">
                      <p className="text-[10px] font-semibold uppercase text-slate-500">
                        Previous
                      </p>
                      <p className="mt-0.5 text-slate-700">
                        {entry.previous_value}
                      </p>
                    </div>
                    <div className="rounded border border-indigo-200 bg-indigo-50/50 px-2.5 py-1.5">
                      <p className="text-[10px] font-semibold uppercase text-indigo-700">
                        Updated
                      </p>
                      <p className="mt-0.5 text-slate-900">{entry.new_value}</p>
                    </div>
                  </div>
                  {entry.reason && (
                    <p className="mt-1.5 text-slate-600">
                      <strong className="font-medium">Note:</strong>{" "}
                      {entry.reason}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {/* Confirmed Requirements summary */}
      <section
        aria-label="Confirmed project requirements"
        className="rounded-xl border border-emerald-200 bg-white p-4 shadow-xs sm:p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheckIcon className="h-4 w-4 text-emerald-700" />
            <h2 className="text-sm font-semibold text-slate-900">
              Confirmed Project Requirements ({confirmedRequirements.length})
            </h2>
          </div>
          <span className="text-xs text-slate-500">
            Source-backed items eligible for scope
          </span>
        </div>

        {confirmedRequirements.length === 0 ? (
          <p className="mt-3 text-xs text-slate-600">
            No requirements are currently confirmed in the client request.
          </p>
        ) : (
          <ul className="mt-3 space-y-2">
            {confirmedRequirements.map((req) => (
              <li
                key={req.id}
                className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-emerald-100 bg-emerald-50/50 px-3 py-2 text-xs"
              >
                <div className="min-w-0 flex-1">
                  <span className="font-mono font-semibold text-emerald-800">
                    {req.id}
                  </span>{" "}
                  <span className="font-medium text-slate-700">
                    ({formatCategoryLabel(req.category)}):
                  </span>{" "}
                  <span className="text-slate-900">{req.description}</span>
                </div>
                <button
                  type="button"
                  onClick={() => onJumpToRequirement(req.id)}
                  className="shrink-0 font-medium text-indigo-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                >
                  View quote
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* 12 Editable Brief Sections grouped */}
      {SECTION_GROUPS.map((group) => (
        <section
          key={group.id}
          aria-label={group.title}
          className="space-y-3"
        >
          <h2 className="text-sm font-semibold text-slate-900">{group.title}</h2>
          <div className="space-y-3">
            {group.keys.map((key) => {
              const section = structuredBrief[key];
              if (!section) return null;
              const isManual =
                section.edit_provenance?.source === "manual_edit";
              const isEditing = editingKey === key;

              return (
                <article
                  key={key}
                  className={`rounded-xl border bg-white p-4 shadow-xs sm:p-5 ${
                    isManual ? "border-indigo-200" : "border-slate-200"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-semibold text-slate-900">
                        {formatCategoryLabel(key)}
                      </h3>
                      <StatusBadge value={section.status} showDot size="xs" />
                      <StatusBadge
                        value={
                          isManual ? "manual_edit" : "ai_extracted"
                        }
                        size="xs"
                      />
                    </div>

                    {!isEditing && (
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => startEdit(key)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                        >
                          <EditIcon className="h-3 w-3" />
                          <span>Edit</span>
                        </button>
                        <CopyButton
                          text={`${formatCategoryLabel(key)}\n${section.value}`}
                          onCopy={onCopy}
                          size="xs"
                          ariaLabel={`Copy ${formatCategoryLabel(key)} section`}
                        />
                      </div>
                    )}
                  </div>

                  {isEditing ? (
                    <div className="mt-3 space-y-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <label
                          htmlFor={`brief-status-${key}`}
                          className="text-xs font-medium text-slate-700"
                        >
                          Section status:
                        </label>
                        <select
                          id={`brief-status-${key}`}
                          value={draftStatus}
                          onChange={(e) => {
                            const next = e.target.value;
                            setDraftStatus(next);
                            setDraftError("");
                            if (next === UNRESOLVED_TEXT) {
                              setDraftValue(UNRESOLVED_TEXT);
                            } else if (draftValue === UNRESOLVED_TEXT) {
                              setDraftValue("");
                            }
                          }}
                          className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
                        >
                          <option value="To be confirmed">
                            To be confirmed
                          </option>
                          <option value="Partial">Partial (draft edit)</option>
                          <option value="Confirmed">
                            Confirmed (verified with client)
                          </option>
                        </select>
                      </div>

                      {draftStatus === UNRESOLVED_TEXT ? (
                        <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700">
                          Unresolved brief sections are strictly saved as{" "}
                          <strong className="font-semibold">
                            “{UNRESOLVED_TEXT}”
                          </strong>{" "}
                          per the BriefReady contract.
                        </div>
                      ) : (
                        <div>
                          <label
                            htmlFor={`brief-val-${key}`}
                            className="sr-only"
                          >
                            Edit {formatCategoryLabel(key)}
                          </label>
                          <textarea
                            id={`brief-val-${key}`}
                            rows={3}
                            value={draftValue}
                            onChange={(e) => {
                              setDraftValue(e.target.value);
                              if (draftError) setDraftError("");
                            }}
                            placeholder={`Enter ${formatCategoryLabel(key).toLowerCase()} details…`}
                            className="w-full rounded-lg border border-indigo-300 bg-white px-3 py-2 text-sm leading-relaxed text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
                          />
                        </div>
                      )}

                      <div>
                        <label
                          htmlFor={`brief-note-${key}`}
                          className="block text-xs font-medium text-slate-600"
                        >
                          Edit reason / note{" "}
                          <span className="font-normal text-slate-400">
                            (recorded in audit history)
                          </span>
                        </label>
                        <input
                          id={`brief-note-${key}`}
                          type="text"
                          value={draftNote}
                          onChange={(e) => setDraftNote(e.target.value)}
                          placeholder="e.g., Proposed draft exclusion pending client sign-off"
                          className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
                        />
                      </div>

                      {draftStatus === "Confirmed" && (
                        <p className="text-[11px] text-amber-800">
                          Only mark a section Confirmed after verifying it with
                          the client in writing.
                        </p>
                      )}

                      {draftError && (
                        <p className="text-xs font-medium text-rose-700">
                          {draftError}
                        </p>
                      )}

                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={cancelEdit}
                          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={() => saveEdit(key)}
                          className="rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                        >
                          Save section
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      <p
                        className={`mt-2.5 text-sm leading-relaxed ${
                          section.status === UNRESOLVED_TEXT
                            ? "italic text-slate-500"
                            : "text-slate-800"
                        }`}
                      >
                        {section.value}
                      </p>

                      {(section.requirement_ids.length > 0 || isManual) && (
                        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2.5 text-[11px] text-slate-500">
                          <div className="flex flex-wrap items-center gap-1">
                            {section.requirement_ids.length > 0 && (
                              <>
                                <span>Refs:</span>
                                {section.requirement_ids.map((reqId) => (
                                  <button
                                    key={reqId}
                                    type="button"
                                    onClick={() => onJumpToRequirement(reqId)}
                                    className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono font-medium text-indigo-700 hover:border-indigo-300 hover:bg-indigo-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                                  >
                                    {reqId}
                                  </button>
                                ))}
                              </>
                            )}
                          </div>
                          {isManual && (
                            <span className="text-indigo-700">
                              Edited by {section.edit_provenance.edited_by || "reviewer"}
                              {section.edit_provenance.edited_at
                                ? ` · ${formatTimestamp(
                                    section.edit_provenance.edited_at
                                  )}`
                                : ""}
                              {section.edit_provenance.previous_value
                                ? ` (prev: "${section.edit_provenance.previous_value.slice(0, 48)}${
                                    section.edit_provenance.previous_value.length > 48
                                      ? "…"
                                      : ""
                                  }")`
                                : ""}
                            </span>
                          )}
                        </div>
                      )}
                    </>
                  )}
                </article>
              );
            })}
          </div>
        </section>
      ))}

      {/* Confirmed Deliverables Checklist */}
      <section
        aria-label="Confirmed deliverables checklist"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Confirmed Deliverables Checklist ({confirmedDeliverables.length})
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Only deliverables tied strictly to Confirmed requirements appear
              here. Checking items tracks review readiness.
            </p>
          </div>
          {confirmedDeliverables.length > 0 && (
            <CopyButton
              text={confirmedDeliverables
                .map(
                  (d) =>
                    `- [${d.checked ? "x" : " "}] ${d.title}: ${d.description}`
                )
                .join("\n")}
              onCopy={onCopy}
              size="xs"
              label="Copy checklist"
            />
          )}
        </div>

        {confirmedDeliverables.length === 0 ? (
          <div className="mt-4">
            <EmptyState
              icon={CheckCircleIcon}
              title="No confirmed deliverables yet"
              description="Missing or unclear requirements cannot enter the confirmed deliverables list."
            />
          </div>
        ) : (
          <ul className="mt-4 space-y-2.5">
            {confirmedDeliverables.map((item) => (
              <li
                key={item.id}
                className="flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50/50 p-3"
              >
                <input
                  id={`deliv-${item.id}`}
                  type="checkbox"
                  checked={Boolean(item.checked)}
                  onChange={() => onToggleDeliverable(item.id)}
                  className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />
                <div className="min-w-0 flex-1">
                  <label
                    htmlFor={`deliv-${item.id}`}
                    className={`flex flex-wrap items-center gap-2 text-sm font-medium ${
                      item.checked
                        ? "text-slate-500 line-through"
                        : "text-slate-900"
                    }`}
                  >
                    <span>{item.title}</span>
                    <StatusBadge value={item.status} size="xs" />
                  </label>
                  <p className="mt-1 text-xs text-slate-600">
                    {item.description}
                  </p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1 text-[11px] text-slate-500">
                    <span>Backed by:</span>
                    {item.requirement_ids.map((reqId) => (
                      <button
                        key={reqId}
                        type="button"
                        onClick={() => onJumpToRequirement(reqId)}
                        className="rounded border border-slate-200 bg-white px-1.5 py-0.5 font-mono font-medium text-indigo-700 hover:border-indigo-300 hover:bg-indigo-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                      >
                        {reqId}
                      </button>
                    ))}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Pending Decisions */}
      <section
        aria-label="Pending decisions"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
      >
        <h2 className="text-sm font-semibold text-slate-900">
          Pending Decisions ({pendingDecisions.length})
        </h2>
        <p className="mt-0.5 text-xs text-slate-500">
          Unresolved unclear or missing items that must be confirmed before
          joining confirmed scope.
        </p>

        {pendingDecisions.length === 0 ? (
          <div className="mt-4">
            <EmptyState
              icon={CheckCircleIcon}
              title="No pending decisions"
              description="Every identified decision is resolved."
            />
          </div>
        ) : (
          <div className="mt-4 divide-y divide-slate-100">
            {pendingDecisions.map((item) => (
              <div
                key={item.id}
                className="flex flex-col gap-2 py-3 sm:flex-row sm:items-start sm:justify-between"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-slate-500">
                      {item.id}
                    </span>
                    <span className="text-sm font-medium text-slate-900">
                      {item.title}
                    </span>
                    <StatusBadge value={item.status} size="xs" showDot />
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    {formatCategoryLabel(item.category)} · {item.reason}
                  </p>
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                  {item.requirement_ids.map((reqId) => (
                    <button
                      key={reqId}
                      type="button"
                      onClick={() => onJumpToRequirement(reqId)}
                      className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[11px] font-medium text-slate-700 hover:border-indigo-300 hover:text-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                    >
                      {reqId}
                    </button>
                  ))}
                  {item.question_id ? (
                    <button
                      type="button"
                      onClick={onJumpToQuestion}
                      className="rounded border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700 hover:bg-indigo-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                    >
                      Ask {item.question_id}
                    </button>
                  ) : (
                    <span className="text-[11px] italic text-slate-400">
                      No linked question
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Client-Ready Scope Confirmation Callout */}
      <section
        aria-label="Client-ready scope confirmation"
        className={`rounded-xl border p-5 ${
          signOffSection?.status === "Confirmed"
            ? "border-emerald-200 bg-emerald-50/50"
            : "border-slate-200 bg-slate-50"
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheckIcon
              className={`h-4 w-4 ${
                signOffSection?.status === "Confirmed"
                  ? "text-emerald-700"
                  : "text-slate-600"
              }`}
            />
            <h2 className="text-sm font-semibold text-slate-900">
              Client-Ready Scope Confirmation
            </h2>
          </div>
          {signOffSection && (
            <StatusBadge value={signOffSection.status} showDot size="xs" />
          )}
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-700">
          {signOffSection?.status === "Confirmed"
            ? signOffSection.value
            : `Written scope confirmation is currently "${
                signOffSection?.status || UNRESOLVED_TEXT
              }". Resolve pending decisions (${pendingDecisions.length}) and obtain written sign-off from an authorized client signatory before kickoff.`}
        </p>
      </section>
    </div>
  );
}
