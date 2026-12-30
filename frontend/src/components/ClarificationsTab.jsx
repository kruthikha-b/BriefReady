import { useMemo, useState } from "react";
import CopyButton from "./CopyButton.jsx";
import { ChevronDownIcon, EditIcon, MessageSquareIcon } from "./Icons.jsx";
import { EmptyState } from "./StateBanner.jsx";
import StatusBadge, { formatCategoryLabel } from "./StatusBadge.jsx";
import {
  cleanClientReason,
  formatQuestionsListText,
  stripInternalIds,
} from "../utils/briefFormatters.js";

const PRIMARY_LIMIT = 6;
const PRIORITY_ORDER = ["Critical", "High", "Medium", "Low"];
const STATUS_FILTERS = ["All", "Open", "Answered", "Deferred"];

/**
 * Compact, priority-grouped clarification questions presented as a clean
 * numbered list ready to send directly to clients (no internal IDs).
 */
export default function ClarificationsTab({
  questions,
  onUpdateQuestion,
  onCopy,
  onJumpToRequirement,
}) {
  const [statusFilter, setStatusFilter] = useState("All");
  const [showAll, setShowAll] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [draftText, setDraftText] = useState("");
  const [draftStatus, setDraftStatus] = useState("Open");
  const [draftError, setDraftError] = useState("");

  const counts = useMemo(
    () =>
      questions.reduce(
        (acc, q) => {
          acc.All += 1;
          acc[q.status] = (acc[q.status] || 0) + 1;
          return acc;
        },
        { All: 0, Open: 0, Answered: 0, Deferred: 0 }
      ),
    [questions]
  );

  const filteredQuestions = useMemo(() => {
    if (statusFilter === "All") return questions;
    return questions.filter((q) => q.status === statusFilter);
  }, [questions, statusFilter]);

  const visibleQuestions = showAll
    ? filteredQuestions
    : filteredQuestions.slice(0, PRIMARY_LIMIT);
  const hiddenCount = Math.max(0, filteredQuestions.length - PRIMARY_LIMIT);

  const grouped = useMemo(() => {
    let runningNumber = 1;
    return PRIORITY_ORDER.map((priority) => {
      const items = visibleQuestions
        .filter((q) => q.priority === priority)
        .map((q) => ({ ...q, displayNumber: runningNumber++ }));
      return { priority, items };
    }).filter((g) => g.items.length > 0);
  }, [visibleQuestions]);

  const copyAllText = useMemo(
    () =>
      formatQuestionsListText(filteredQuestions, {
        includeReason: true,
        includeStatus: statusFilter === "All",
        clientFacing: true,
      }),
    [filteredQuestions, statusFilter]
  );

  function startEdit(q) {
    setEditingId(q.id);
    setDraftText(q.question);
    setDraftStatus(q.status);
    setDraftError("");
  }

  function cancelEdit() {
    setEditingId(null);
    setDraftText("");
    setDraftError("");
  }

  function saveEdit(q) {
    const trimmed = draftText.trim();
    if (!trimmed) {
      setDraftError("Question text cannot be empty.");
      return;
    }
    onUpdateQuestion(q.id, { question: trimmed, status: draftStatus });
    setEditingId(null);
    setDraftError("");
  }

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-3.5 sm:flex-row sm:items-center sm:justify-between">
        <div
          role="group"
          aria-label="Filter questions by status"
          className="flex flex-wrap gap-1.5"
        >
          {STATUS_FILTERS.map((status) => {
            const active = statusFilter === status;
            return (
              <button
                key={status}
                type="button"
                aria-pressed={active}
                onClick={() => setStatusFilter(status)}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8] ${
                  active
                    ? "border-[#101830] bg-[#101830] text-white"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                <span>{status}</span>
                <span
                  className={`rounded-full px-1.5 text-[11px] tabular-nums ${
                    active ? "bg-white/20 text-white" : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {counts[status]}
                </span>
              </button>
            );
          })}
        </div>

        {filteredQuestions.length > 0 && (
          <CopyButton
            text={copyAllText}
            onCopy={onCopy}
            variant="primary"
            label={`Copy questions (${filteredQuestions.length})`}
            copiedLabel="Questions copied"
          />
        )}
      </div>

      {grouped.length === 0 ? (
        <EmptyState
          icon={MessageSquareIcon}
          title={
            questions.length === 0
              ? "No clarification questions needed"
              : "No questions match this filter"
          }
          description={
            questions.length === 0
              ? "All applicable items look clear."
              : "Choose another filter to view remaining questions."
          }
          action={
            statusFilter !== "All" ? (
              <button
                type="button"
                onClick={() => setStatusFilter("All")}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Show all questions
              </button>
            ) : null
          }
        />
      ) : (
        <div className="space-y-4">
          {grouped.map(({ priority, items }) => (
            <section
              key={priority}
              aria-label={`${priority} priority questions`}
              className="overflow-hidden rounded-xl border border-slate-200 bg-white"
            >
              <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50/70 px-4 py-2.5">
                <div className="flex items-center gap-2">
                  <StatusBadge
                    value={priority}
                    label={`${priority} priority`}
                    size="xs"
                    showDot
                  />
                  <span className="text-xs text-slate-500 tabular-nums">
                    {items.length}
                  </span>
                </div>
              </div>

              <ol className="divide-y divide-slate-100">
                {items.map((q) => {
                  const isEditing = editingId === q.id;
                  const cleanQuestion = stripInternalIds(q.question);
                  const cleanReason = cleanClientReason(q.reason);
                  return (
                    <li key={q.id} className="px-4 py-3">
                      {isEditing ? (
                        <div className="space-y-2.5">
                          <textarea
                            rows={3}
                            value={draftText}
                            onChange={(e) => {
                              setDraftText(e.target.value);
                              if (draftError) setDraftError("");
                            }}
                            aria-label="Edit clarification question"
                            className="w-full rounded-lg border border-[#5448B8]/50 bg-white px-3 py-2 text-sm text-[#101830] focus:border-[#5448B8] focus:outline-none focus:ring-2 focus:ring-[#5448B8]/15"
                          />
                          {draftError && (
                            <p className="text-xs text-rose-700">{draftError}</p>
                          )}
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <select
                              value={draftStatus}
                              onChange={(e) => setDraftStatus(e.target.value)}
                              aria-label="Question status"
                              className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs text-[#101830]"
                            >
                              <option value="Open">Open</option>
                              <option value="Answered">Answered</option>
                              <option value="Deferred">Deferred</option>
                            </select>
                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={cancelEdit}
                                className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                              >
                                Cancel
                              </button>
                              <button
                                type="button"
                                onClick={() => saveEdit(q)}
                                className="rounded-md bg-[#101830] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#5448B8]"
                              >
                                Save
                              </button>
                            </div>
                          </div>
                        </div>
                      ) : (
                        <div className="flex items-start gap-3">
                          <span className="mt-0.5 w-5 shrink-0 text-right text-xs font-semibold text-slate-400 tabular-nums">
                            {q.displayNumber}.
                          </span>
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <p className="min-w-0 flex-1 text-sm leading-relaxed text-[#101830]">
                                {cleanQuestion}
                              </p>
                              <div className="flex shrink-0 items-center gap-1.5">
                                {q.status === "Open" ? (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      onUpdateQuestion(q.id, { status: "Answered" })
                                    }
                                    className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-emerald-700 hover:bg-emerald-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500"
                                  >
                                    Mark answered
                                  </button>
                                ) : (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      onUpdateQuestion(q.id, { status: "Open" })
                                    }
                                    className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                                  >
                                    Reopen
                                  </button>
                                )}
                                <button
                                  type="button"
                                  onClick={() => startEdit(q)}
                                  aria-label="Edit question"
                                  className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-[#101830] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
                                >
                                  <EditIcon className="h-3.5 w-3.5" />
                                </button>
                                <CopyButton
                                  text={cleanQuestion}
                                  onCopy={onCopy}
                                  size="xs"
                                  ariaLabel="Copy question"
                                />
                              </div>
                            </div>

                            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                              <span className="font-medium text-slate-600">
                                {formatCategoryLabel(q.category)}
                              </span>
                              {q.status !== "Open" && (
                                <StatusBadge value={q.status} size="xs" />
                              )}
                              {cleanReason && (
                                <span>
                                  <strong className="font-medium text-slate-600">
                                    Why this matters:
                                  </strong>{" "}
                                  {cleanReason}
                                </span>
                              )}
                              {q.requirement_ids.length > 0 && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    onJumpToRequirement(q.requirement_ids[0])
                                  }
                                  className="font-medium text-[#5448B8] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
                                >
                                  View source
                                </button>
                              )}
                            </div>
                          </div>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ol>
            </section>
          ))}

          {hiddenCount > 0 && (
            <button
              type="button"
              onClick={() => setShowAll((prev) => !prev)}
              className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
            >
              <ChevronDownIcon
                className={`h-3.5 w-3.5 transition-transform ${
                  showAll ? "rotate-180" : ""
                }`}
              />
              <span>
                {showAll
                  ? "Show fewer questions"
                  : `Show ${hiddenCount} more question${hiddenCount === 1 ? "" : "s"}`}
              </span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}
