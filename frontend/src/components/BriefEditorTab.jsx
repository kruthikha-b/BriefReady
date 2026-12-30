import { useEffect, useMemo, useRef, useState } from "react";
import CopyButton from "./CopyButton.jsx";
import {
  AlertTriangleIcon,
  CheckCircleIcon,
  CheckIcon,
  ChevronDownIcon,
  DownloadIcon,
  EditIcon,
  SpinnerIcon,
} from "./Icons.jsx";
import { EmptyState } from "./StateBanner.jsx";
import StatusBadge, { formatCategoryLabel } from "./StatusBadge.jsx";
import {
  UNRESOLVED_TEXT,
  buildWrittenScopeConfirmationDraft,
  cleanClientReason,
  deriveProjectTitle,
  formatCompleteBriefText,
  formatDeliverablesChecklistText,
  formatScopeConfirmationText,
  getPartialContextForSection,
  isManuallyEdited,
  stripInternalIds,
} from "../utils/briefFormatters.js";

const SUB_TABS = [
  { id: "brief", label: "Brief" },
  { id: "deliverables", label: "Deliverables Checklist" },
  { id: "pending", label: "Pending Decisions" },
  { id: "confirmation", label: "Client Confirmation" },
];

/**
 * Clean Project Brief workspace with secondary sub-navigation:
 * Brief | Deliverables Checklist | Pending Decisions | Client Confirmation
 */
export default function BriefEditorTab({
  analysis,
  clientLabel = "",
  structuredBrief,
  confirmedDeliverables,
  pendingDecisions,
  requirements,
  questions,
  provenance,
  onUpdateBriefSection,
  onToggleDeliverable,
  onUpdateDeliverable,
  onCopy,
  onExportPdf,
  onJumpToQuestion,
  onJumpToRequirement,
}) {
  const [subTab, setSubTab] = useState("brief");
  const [editingKey, setEditingKey] = useState(null);
  const [draftValue, setDraftValue] = useState("");
  const [draftStatus, setDraftStatus] = useState("Partial");
  const [draftError, setDraftError] = useState("");

  const [editingDelivId, setEditingDelivId] = useState(null);
  const [delivDraftTitle, setDelivDraftTitle] = useState("");
  const [delivDraftDesc, setDelivDraftDesc] = useState("");

  const [exportMenuOpen, setExportMenuOpen] = useState(false);
  const [pdfStatus, setPdfStatus] = useState("idle"); // idle | exporting | success | error
  const [pdfMessage, setPdfMessage] = useState("");
  const menuRef = useRef(null);
  const pdfTimerRef = useRef(null);

  useEffect(() => {
    function handleOutside(event) {
      if (menuRef.current && !menuRef.current.contains(event.target)) {
        setExportMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutside);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      if (pdfTimerRef.current) clearTimeout(pdfTimerRef.current);
    };
  }, []);

  const effectiveAnalysis = useMemo(
    () =>
      analysis || {
        structured_brief: structuredBrief,
        confirmed_deliverables: confirmedDeliverables,
        pending_decisions: pendingDecisions,
        requirements,
        prioritised_questions: questions,
        provenance,
      },
    [
      analysis,
      structuredBrief,
      confirmedDeliverables,
      pendingDecisions,
      requirements,
      questions,
      provenance,
    ]
  );

  const projectTitle = deriveProjectTitle(effectiveAnalysis, clientLabel);
  const budgetCtx = useMemo(
    () => getPartialContextForSection("budget", effectiveAnalysis),
    [effectiveAnalysis]
  );
  const timelineCtx = useMemo(
    () => getPartialContextForSection("timeline", effectiveAnalysis),
    [effectiveAnalysis]
  );
  const completeBriefText = useMemo(
    () => formatCompleteBriefText(effectiveAnalysis, clientLabel),
    [effectiveAnalysis, clientLabel]
  );
  const confirmationText = useMemo(
    () => formatScopeConfirmationText(effectiveAnalysis, clientLabel),
    [effectiveAnalysis, clientLabel]
  );
  const reviewedCount = confirmedDeliverables.filter((d) => d.checked).length;

  async function handleExport(mode) {
    setExportMenuOpen(false);
    if (!onExportPdf || pdfStatus === "exporting") return;
    if (pdfTimerRef.current) clearTimeout(pdfTimerRef.current);
    setPdfStatus("exporting");
    setPdfMessage("");
    await new Promise((resolve) => setTimeout(resolve, 0));
    try {
      const result = await Promise.resolve(onExportPdf(mode));
      if (result && result.ok === false) {
        throw new Error(result.error || "Failed to generate PDF.");
      }
      setPdfStatus("success");
      setPdfMessage(
        `Exported ${mode === "detailed" ? "detailed report" : "client-ready brief"} (${result?.filename || "PDF"})`
      );
      pdfTimerRef.current = setTimeout(() => {
        setPdfStatus("idle");
        setPdfMessage("");
      }, 4000);
    } catch (error) {
      setPdfStatus("error");
      setPdfMessage(error?.message || "Unable to export PDF. Please try again.");
    }
  }

  function startSectionEdit(key) {
    const section = structuredBrief[key];
    if (!section) return;
    setEditingKey(key);
    if (key === "written_scope_confirmation") {
      setDraftValue(
        isManuallyEdited(section) && section.value !== UNRESOLVED_TEXT
          ? section.value
          : buildWrittenScopeConfirmationDraft(effectiveAnalysis, clientLabel)
      );
      setDraftStatus("Partial");
    } else {
      setDraftValue(section.status === UNRESOLVED_TEXT ? "" : section.value);
      setDraftStatus(section.status === "Confirmed" ? "Confirmed" : "Partial");
    }
    setDraftError("");
  }

  function saveSectionEdit(key) {
    if (draftStatus === UNRESOLVED_TEXT) {
      onUpdateBriefSection(key, {
        value: UNRESOLVED_TEXT,
        status: UNRESOLVED_TEXT,
      });
      setEditingKey(null);
      setDraftError("");
      return;
    }
    const trimmed = draftValue.trim();
    if (!trimmed) {
      setDraftError(`Enter text or change status to "${UNRESOLVED_TEXT}".`);
      return;
    }
    onUpdateBriefSection(key, {
      value: trimmed,
      status: draftStatus,
    });
    setEditingKey(null);
    setDraftError("");
  }

  function startDeliverableEdit(item) {
    setEditingDelivId(item.id);
    setDelivDraftTitle(item.title);
    setDelivDraftDesc(item.description);
  }

  function saveDeliverableEdit(id) {
    const title = delivDraftTitle.trim();
    if (!title) return;
    if (onUpdateDeliverable) {
      onUpdateDeliverable(id, {
        title,
        description: delivDraftDesc.trim() || title,
      });
    }
    setEditingDelivId(null);
  }

  function renderEditableCard(key, { overrideSummary = null, compact = false } = {}) {
    const section = structuredBrief[key] || {
      value: UNRESOLVED_TEXT,
      status: UNRESOLVED_TEXT,
      requirement_ids: [],
    };
    const isManual = isManuallyEdited(section);
    const isEditing = editingKey === key;
    const isUnresolved = section.status === UNRESOLVED_TEXT && !overrideSummary;
    const displayValue =
      overrideSummary || (section.status === UNRESOLVED_TEXT ? UNRESOLVED_TEXT : stripInternalIds(section.value));

    return (
      <article
        className={`rounded-xl border bg-white ${compact ? "p-3.5" : "p-4"} ${
          isManual ? "border-indigo-200" : "border-slate-200"
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-900">
              {formatCategoryLabel(key)}
            </h3>
            {section.status !== UNRESOLVED_TEXT && (
              <StatusBadge value={section.status} size="xs" showDot />
            )}
            {isManual && <StatusBadge value="manual_edit" label="Edited" size="xs" />}
          </div>
          {!isEditing && (
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => startSectionEdit(key)}
                className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
              >
                <EditIcon className="h-3 w-3" />
                <span>Edit</span>
              </button>
              <CopyButton
                text={`${formatCategoryLabel(key)}\n${displayValue}`}
                onCopy={onCopy}
                size="xs"
                ariaLabel={`Copy ${formatCategoryLabel(key)}`}
              />
            </div>
          )}
        </div>

        {isEditing ? (
          <div className="mt-3 space-y-2.5">
            <select
              value={draftStatus}
              onChange={(e) => {
                const next = e.target.value;
                setDraftStatus(next);
                if (next === UNRESOLVED_TEXT) setDraftValue(UNRESOLVED_TEXT);
                else if (draftValue === UNRESOLVED_TEXT) setDraftValue("");
              }}
              aria-label={`${formatCategoryLabel(key)} status`}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-800"
            >
              <option value="To be confirmed">To be confirmed</option>
              <option value="Partial">Draft / Partial</option>
              <option value="Confirmed">Confirmed with client</option>
            </select>

            {draftStatus !== UNRESOLVED_TEXT && (
              <textarea
                rows={3}
                value={draftValue}
                onChange={(e) => {
                  setDraftValue(e.target.value);
                  if (draftError) setDraftError("");
                }}
                aria-label={`Edit ${formatCategoryLabel(key)}`}
                className="w-full rounded-lg border border-indigo-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
              />
            )}

            {draftError && <p className="text-xs text-rose-700">{draftError}</p>}

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditingKey(null)}
                className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => saveSectionEdit(key)}
                className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
              >
                Save
              </button>
            </div>
          </div>
        ) : (
          <p
            className={`mt-2 text-sm leading-relaxed ${
              isUnresolved ? "italic text-slate-500" : "text-slate-700"
            }`}
          >
            {displayValue}
          </p>
        )}
      </article>
    );
  }

  return (
    <div className="space-y-4">
      {/* Top toolbar with secondary nav + accessible Copy / Export PDF menu */}
      <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-3.5 sm:flex-row sm:items-center sm:justify-between">
        <div
          role="tablist"
          aria-label="Project brief sections"
          className="flex flex-wrap gap-1"
        >
          {SUB_TABS.map((t) => {
            const active = subTab === t.id;
            const count =
              t.id === "deliverables"
                ? confirmedDeliverables.length
                : t.id === "pending"
                ? pendingDecisions.length
                : null;
            return (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => {
                  setSubTab(t.id);
                  setEditingKey(null);
                  setEditingDelivId(null);
                }}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
                  active
                    ? "bg-indigo-50 text-indigo-800 ring-1 ring-indigo-200"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <span>{t.label}</span>
                {count !== null && (
                  <span className="rounded-full bg-white px-1.5 text-[11px] tabular-nums text-slate-600 ring-1 ring-slate-200">
                    {count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <CopyButton
            text={completeBriefText}
            onCopy={onCopy}
            label="Copy brief"
            copiedLabel="Copied"
          />

          <div className="relative" ref={menuRef}>
            <button
              type="button"
              disabled={!onExportPdf || pdfStatus === "exporting"}
              aria-expanded={exportMenuOpen}
              aria-haspopup="menu"
              onClick={() => setExportMenuOpen((prev) => !prev)}
              className="inline-flex items-center gap-1.5 rounded-md bg-[#101830] px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[#5448B8] disabled:cursor-not-allowed disabled:bg-slate-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
            >
              {pdfStatus === "exporting" ? (
                <SpinnerIcon className="h-3.5 w-3.5" />
              ) : pdfStatus === "success" ? (
                <CheckIcon className="h-3.5 w-3.5" />
              ) : (
                <DownloadIcon className="h-3.5 w-3.5" />
              )}
              <span>
                {pdfStatus === "exporting" ? "Exporting…" : "Export PDF"}
              </span>
              <ChevronDownIcon className="h-3 w-3 opacity-80" />
            </button>

            {exportMenuOpen && (
              <div
                role="menu"
                className="absolute right-0 z-20 mt-1.5 w-60 rounded-lg border border-slate-200 bg-white p-1 shadow-lg"
              >
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => handleExport("client")}
                  className="block w-full rounded-md px-3 py-2 text-left hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                >
                  <span className="block text-xs font-semibold text-slate-900">
                    Client-ready brief
                  </span>
                  <span className="block text-[11px] text-slate-500">
                    Clean A4 brief without internal IDs or diagnostics
                  </span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => handleExport("detailed")}
                  className="block w-full rounded-md px-3 py-2 text-left hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                >
                  <span className="block text-xs font-semibold text-slate-900">
                    Detailed analysis report
                  </span>
                  <span className="block text-[11px] text-slate-500">
                    Includes source quotes, readiness, risks, and provenance
                  </span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* PDF status toast */}
      {pdfStatus === "success" && pdfMessage && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs font-medium text-emerald-800"
        >
          <CheckIcon className="h-3.5 w-3.5 shrink-0" />
          <span>{pdfMessage}</span>
        </div>
      )}
      {pdfStatus === "error" && pdfMessage && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-medium text-rose-800"
        >
          <AlertTriangleIcon className="h-3.5 w-3.5 shrink-0" />
          <span>{pdfMessage}</span>
        </div>
      )}

      {/* SUB-TAB 1: BRIEF */}
      {subTab === "brief" && (
        <div className="space-y-4">
          {renderEditableCard("objectives")}

          {/* Scope & Features without excessive duplication */}
          <div className="grid gap-4 md:grid-cols-2">
            {renderEditableCard("scope")}
            {renderEditableCard("features")}
          </div>

          {renderEditableCard("constraints")}

          {/* Budget & Timeline side by side (preserving partial client estimates!) */}
          <div className="grid gap-4 md:grid-cols-2">
            {renderEditableCard("budget", {
              overrideSummary: budgetCtx.hasPartial ? budgetCtx.summary : null,
            })}
            {renderEditableCard("timeline", {
              overrideSummary: timelineCtx.hasPartial ? timelineCtx.summary : null,
            })}
          </div>

          {/* Client & Developer Responsibilities + Dependencies side by side */}
          <div className="grid gap-4 md:grid-cols-2">
            {renderEditableCard("responsibilities")}
            {renderEditableCard("dependencies")}
          </div>

          {/* Compact list rows for remaining terms (avoids oversized "To be confirmed" cards) */}
          <div className="divide-y divide-slate-100 overflow-hidden rounded-xl border border-slate-200 bg-white">
            {["exclusions", "revision_limits", "acceptance_criteria"].map((key) => {
              const section = structuredBrief[key] || {
                value: UNRESOLVED_TEXT,
                status: UNRESOLVED_TEXT,
              };
              const isManual = isManuallyEdited(section);
              const isEditing = editingKey === key;
              const isUnresolved = section.status === UNRESOLVED_TEXT;
              const displayValue = isUnresolved
                ? UNRESOLVED_TEXT
                : stripInternalIds(section.value);

              if (isEditing) {
                return (
                  <div key={key} className="p-4">
                    {renderEditableCard(key, { compact: true })}
                  </div>
                );
              }
              return (
                <div
                  key={key}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                >
                  <div className="min-w-0 flex-1 sm:flex sm:items-baseline sm:gap-4">
                    <h3 className="w-40 shrink-0 text-sm font-medium text-[#101830]">
                      {formatCategoryLabel(key)}
                    </h3>
                    <p
                      className={`text-sm ${
                        isUnresolved ? "italic text-slate-500" : "text-slate-700"
                      }`}
                    >
                      {displayValue}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    {isManual && <StatusBadge value="manual_edit" label="Edited" size="xs" />}
                    <button
                      type="button"
                      onClick={() => startSectionEdit(key)}
                      aria-label={`Edit ${formatCategoryLabel(key)}`}
                      className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-[#101830] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
                    >
                      <EditIcon className="h-3.5 w-3.5" />
                    </button>
                    <CopyButton
                      text={`${formatCategoryLabel(key)}\n${displayValue}`}
                      onCopy={onCopy}
                      size="xs"
                      ariaLabel={`Copy ${formatCategoryLabel(key)}`}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* SUB-TAB 2: DELIVERABLES CHECKLIST */}
      {subTab === "deliverables" && (
        <section
          aria-label="Deliverables checklist"
          className="rounded-xl border border-slate-200 bg-white p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Deliverables Checklist
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                {reviewedCount} of {confirmedDeliverables.length} reviewed ·
                Checking items tracks your review only and does not change
                requirement confirmation or completeness score.
              </p>
            </div>
            {confirmedDeliverables.length > 0 && (
              <CopyButton
                text={formatDeliverablesChecklistText(confirmedDeliverables)}
                onCopy={onCopy}
                size="xs"
                label="Copy checklist"
                copiedLabel="Checklist copied"
              />
            )}
          </div>

          {confirmedDeliverables.length === 0 ? (
            <div className="mt-4">
              <EmptyState
                icon={CheckCircleIcon}
                title="No confirmed deliverables yet"
                description="Only verified, confirmed requirements appear in this checklist."
              />
            </div>
          ) : (
            <ul className="mt-4 divide-y divide-slate-100">
              {confirmedDeliverables.map((item) => {
                const isEditingItem = editingDelivId === item.id;
                const showDesc =
                  item.description &&
                  item.description.replace(/\.$/, "").trim().toLowerCase() !==
                    item.title.replace(/\.$/, "").trim().toLowerCase();
                return (
                  <li key={item.id} className="py-3">
                    {isEditingItem ? (
                      <div className="space-y-2 rounded-lg border border-indigo-200 bg-indigo-50/30 p-3">
                        <input
                          type="text"
                          value={delivDraftTitle}
                          onChange={(e) => setDelivDraftTitle(e.target.value)}
                          aria-label="Edit deliverable title"
                          className="w-full rounded-md border border-indigo-300 bg-white px-2.5 py-1.5 text-sm text-slate-900"
                        />
                        <textarea
                          rows={2}
                          value={delivDraftDesc}
                          onChange={(e) => setDelivDraftDesc(e.target.value)}
                          aria-label="Edit deliverable description"
                          className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
                        />
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setEditingDelivId(null)}
                            className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700"
                          >
                            Cancel
                          </button>
                          <button
                            type="button"
                            onClick={() => saveDeliverableEdit(item.id)}
                            className="rounded-md bg-slate-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-700"
                          >
                            Save
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex items-start gap-3">
                        <input
                          id={`deliv-${item.id}`}
                          type="checkbox"
                          checked={Boolean(item.checked)}
                          onChange={() => onToggleDeliverable(item.id)}
                          className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                        />
                        <label
                          htmlFor={`deliv-${item.id}`}
                          className="min-w-0 flex-1 cursor-pointer"
                        >
                          <span
                            className={`block text-sm font-medium ${
                              item.checked
                                ? "text-slate-400 line-through"
                                : "text-slate-900"
                            }`}
                          >
                            {item.title}
                          </span>
                          {showDesc && (
                            <span className="mt-0.5 block text-xs leading-relaxed text-slate-600">
                              {item.description}
                            </span>
                          )}
                        </label>
                        <div className="flex shrink-0 items-center gap-2">
                          {onUpdateDeliverable && (
                            <button
                              type="button"
                              onClick={() => startDeliverableEdit(item)}
                              aria-label={`Edit ${item.title}`}
                              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                            >
                              <EditIcon className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {item.requirement_ids.length > 0 && (
                            <button
                              type="button"
                              onClick={() =>
                                onJumpToRequirement(item.requirement_ids[0])
                              }
                              className="text-xs font-medium text-indigo-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                            >
                              View source
                            </button>
                          )}
                        </div>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}

      {/* SUB-TAB 3: PENDING DECISIONS */}
      {subTab === "pending" && (
        <section
          aria-label="Pending decisions"
          className="rounded-xl border border-slate-200 bg-white p-5"
        >
          <h2 className="text-sm font-semibold text-slate-900">
            Pending Decisions ({pendingDecisions.length})
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            These unresolved items are kept separate from confirmed deliverables
            until clarified with the client.
          </p>

          {pendingDecisions.length === 0 ? (
            <div className="mt-4">
              <EmptyState
                icon={CheckCircleIcon}
                title="No pending decisions"
                description="All applicable items are currently addressed."
              />
            </div>
          ) : (
            <ul className="mt-4 divide-y divide-slate-100">
              {pendingDecisions.map((item) => (
                <li
                  key={item.id}
                  className="flex flex-wrap items-start justify-between gap-3 py-3"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-slate-900">
                        {stripInternalIds(item.title)}
                      </span>
                      <StatusBadge value={item.status} size="xs" showDot />
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-slate-600">
                      {cleanClientReason(item.reason)}
                    </p>
                  </div>

                  {item.question_id && (
                    <button
                      type="button"
                      onClick={() => onJumpToQuestion(item.question_id)}
                      className="shrink-0 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-indigo-700 hover:border-indigo-300 hover:bg-indigo-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                    >
                      Open question
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {/* SUB-TAB 4: CLIENT CONFIRMATION */}
      {subTab === "confirmation" && (
        <section
          aria-label="Client scope confirmation"
          className="rounded-xl border border-slate-200 bg-white p-6"
        >
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-4">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">
                Client Scope Confirmation
              </h2>
              <p className="mt-0.5 text-sm text-slate-600">{projectTitle}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge
                value="Open"
                label="Awaiting client confirmation"
                showDot
                size="xs"
              />
              {editingKey !== "written_scope_confirmation" && (
                <>
                  <button
                    type="button"
                    onClick={() => startSectionEdit("written_scope_confirmation")}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                  >
                    <EditIcon className="h-3.5 w-3.5" />
                    <span>Edit</span>
                  </button>
                  <CopyButton
                    text={confirmationText}
                    onCopy={onCopy}
                    variant="primary"
                    label="Copy confirmation"
                    copiedLabel="Confirmation copied"
                  />
                </>
              )}
            </div>
          </div>

          {editingKey === "written_scope_confirmation" ? (
            <div className="mt-4 space-y-3">
              <textarea
                rows={16}
                value={draftValue}
                onChange={(e) => setDraftValue(e.target.value)}
                aria-label="Edit client confirmation document"
                className="w-full rounded-lg border border-indigo-300 bg-white p-3.5 text-sm leading-relaxed text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setEditingKey(null)}
                  className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={() => saveSectionEdit("written_scope_confirmation")}
                  className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
                >
                  Save confirmation
                </button>
              </div>
            </div>
          ) : isManuallyEdited(structuredBrief.written_scope_confirmation) ? (
            <div className="mt-5 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">
              {structuredBrief.written_scope_confirmation.value}
            </div>
          ) : (
            <div className="mt-5 space-y-6 text-sm text-slate-700">
              {/* Project overview */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  1. Project Overview
                </h3>
                <p className="mt-1.5 leading-relaxed text-slate-800">
                  {structuredBrief.objectives?.status !== UNRESOLVED_TEXT
                    ? stripInternalIds(structuredBrief.objectives.value)
                    : "Project overview to be confirmed based on the requested deliverables below."}
                </p>
              </div>

              {/* Client-stated requested deliverables */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  2. Client-Stated Requested Deliverables
                </h3>
                {confirmedDeliverables.length === 0 ? (
                  <p className="mt-1.5 italic text-slate-500">To be confirmed</p>
                ) : (
                  <ul className="mt-1.5 list-disc space-y-1 pl-5 text-slate-800">
                    {confirmedDeliverables.map((item) => (
                      <li key={item.id}>{stripInternalIds(item.title)}</li>
                    ))}
                  </ul>
                )}
              </div>

              {/* Budget & Timeline table */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  3. Budget &amp; Delivery Timeline
                </h3>
                <table className="mt-2 w-full border-collapse text-left text-sm">
                  <tbody className="divide-y divide-slate-200 border border-slate-200">
                    <tr>
                      <th className="w-44 bg-slate-50 px-3 py-2 font-medium text-slate-700">
                        Budget
                      </th>
                      <td className="px-3 py-2 text-slate-800">
                        {budgetCtx.summary}
                      </td>
                    </tr>
                    <tr>
                      <th className="bg-slate-50 px-3 py-2 font-medium text-slate-700">
                        Delivery timeline
                      </th>
                      <td className="px-3 py-2 text-slate-800">
                        {timelineCtx.summary}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              {/* Responsibilities */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  4. Client &amp; Developer Responsibilities
                </h3>
                <p className="mt-1.5 leading-relaxed">
                  {structuredBrief.responsibilities?.status !== UNRESOLVED_TEXT
                    ? stripInternalIds(structuredBrief.responsibilities.value)
                    : "To be confirmed before kickoff (covering copy, assets, accounts, testing, and launch setup)."}
                </p>
                {structuredBrief.dependencies?.status !== UNRESOLVED_TEXT && (
                  <p className="mt-1 leading-relaxed text-slate-600">
                    <strong className="font-medium text-slate-800">
                      Dependencies:
                    </strong>{" "}
                    {stripInternalIds(structuredBrief.dependencies.value)}
                  </p>
                )}
              </div>

              {/* Boundaries & Included revisions */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  5. Scope Boundaries &amp; Included Revisions
                </h3>
                <ul className="mt-1.5 list-disc space-y-1 pl-5">
                  <li>
                    <strong className="font-medium text-slate-800">
                      Out of scope:
                    </strong>{" "}
                    {structuredBrief.exclusions?.status !== UNRESOLVED_TEXT
                      ? stripInternalIds(structuredBrief.exclusions.value)
                      : "To be confirmed"}
                  </li>
                  <li>
                    <strong className="font-medium text-slate-800">
                      Included revisions:
                    </strong>{" "}
                    {structuredBrief.revision_limits?.status !== UNRESOLVED_TEXT
                      ? stripInternalIds(structuredBrief.revision_limits.value)
                      : "To be confirmed"}
                  </li>
                </ul>
              </div>

              {/* Acceptance Criteria */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  6. Acceptance Criteria
                </h3>
                <p className="mt-1.5 leading-relaxed">
                  {structuredBrief.acceptance_criteria?.status !== UNRESOLVED_TEXT
                    ? stripInternalIds(structuredBrief.acceptance_criteria.value)
                    : "Conditions for final review and approval to be confirmed."}
                </p>
              </div>

              {/* Outstanding Decisions */}
              {pendingDecisions.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    7. Important Outstanding Decisions
                  </h3>
                  <ul className="mt-1.5 list-disc space-y-1 pl-5">
                    {pendingDecisions.map((item) => (
                      <li key={item.id}>
                        <strong className="font-medium text-slate-800">
                          {stripInternalIds(item.title)}:
                        </strong>{" "}
                        {cleanClientReason(item.reason)}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Approval request */}
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Written Approval Request
                </h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-700">
                  Please review the requested deliverables, boundaries, and
                  outstanding decisions above, then reply in writing to confirm
                  what is agreed and authorise kickoff. Explicitly requested
                  items are not treated as mutually agreed until confirmed.
                </p>
                <div className="mt-4 grid gap-3 border-t border-slate-200 pt-3 text-xs sm:grid-cols-2">
                  <div>
                    <span className="font-medium text-slate-500">
                      Authorised approver
                    </span>
                    <p className="mt-0.5 font-medium text-slate-800">
                      To be confirmed
                    </p>
                  </div>
                  <div>
                    <span className="font-medium text-slate-500">
                      Confirmation status
                    </span>
                    <p className="mt-0.5 font-medium text-amber-800">
                      Awaiting client confirmation
                    </p>
                  </div>
                </div>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
