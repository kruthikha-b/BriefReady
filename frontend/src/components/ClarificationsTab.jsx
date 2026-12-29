import { useMemo, useState } from "react";
import CopyButton from "./CopyButton.jsx";
import { EditIcon, MessageSquareIcon } from "./Icons.jsx";
import { EmptyState } from "./StateBanner.jsx";
import StatusBadge, { formatCategoryLabel } from "./StatusBadge.jsx";

const PRIORITY_ORDER = ["Critical", "High", "Medium", "Low"];
const STATUS_FILTERS = ["All", "Open", "Answered", "Deferred"];

const PRIORITY_GROUP_ACCENT = {
  Critical: "border-l-rose-500",
  High: "border-l-rose-400",
  Medium: "border-l-amber-400",
  Low: "border-l-slate-300",
};

function formatQuestionsForCopy(questions) {
  return PRIORITY_ORDER.flatMap((priority) => {
    const group = questions.filter((q) => q.priority === priority);
    if (group.length === 0) return [];
    return [
      `## ${priority} Priority`,
      ...group.map(
        (q, idx) =>
          `${idx + 1}. [${q.id} | ${formatCategoryLabel(q.category)} | ${q.status}] ${q.question}`
      ),
      "",
    ];
  })
    .join("\n")
    .trim();
}

/**
 * Prioritised clarification questions with inline review, edit, and copy
 * controls (Owner: Durga). Persists edits via Sulakshana's callback prop.
 */
export default function ClarificationsTab({
  questions,
  onUpdateQuestion,
  onCopy,
  onJumpToRequirement,
}) {
  const [statusFilter, setStatusFilter] = useState("All");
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

  const visibleQuestions = useMemo(() => {
    if (statusFilter === "All") return questions;
    return questions.filter((q) => q.status === statusFilter);
  }, [questions, statusFilter]);

  const grouped = useMemo(
    () =>
      PRIORITY_ORDER.map((priority) => ({
        priority,
        items: visibleQuestions.filter((q) => q.priority === priority),
      })).filter((group) => group.items.length > 0),
    [visibleQuestions]
  );

  const copyAllText = useMemo(
    () => formatQuestionsForCopy(visibleQuestions),
    [visibleQuestions]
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
    <div className="space-y-5">
      {/* Header toolbar */}
      <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs sm:flex-row sm:items-center sm:justify-between">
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
                className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
                  active
                    ? "border-indigo-600 bg-indigo-600 text-white"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                <span>{status}</span>
                <span
                  className={`rounded-full px-1.5 py-0.25 text-[11px] tabular-nums ${
                    active
                      ? "bg-white/20 text-white"
                      : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {counts[status]}
                </span>
              </button>
            );
          })}
        </div>

        {visibleQuestions.length > 0 && (
          <CopyButton
            text={copyAllText}
            onCopy={onCopy}
            label={`Copy ${statusFilter === "All" ? "all" : statusFilter.toLowerCase()} (${visibleQuestions.length})`}
            copiedLabel="Questions copied"
          />
        )}
      </div>

      {/* Grouped questions */}
      {grouped.length === 0 ? (
        <EmptyState
          icon={MessageSquareIcon}
          title={
            questions.length === 0
              ? "No clarification questions generated"
              : "No questions match this status filter"
          }
          description={
            questions.length === 0
              ? "All applicable dimensions appear clear or no follow-up questions were returned."
              : "Switch to another status filter to view the remaining questions."
          }
          action={
            statusFilter !== "All" ? (
              <button
                type="button"
                onClick={() => setStatusFilter("All")}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
              >
                Show all questions
              </button>
            ) : null
          }
        />
      ) : (
        <div className="space-y-6">
          {grouped.map(({ priority, items }) => (
            <section
              key={priority}
              aria-label={`${priority} priority questions`}
              className="space-y-3"
            >
              <div className="flex items-center gap-2">
                <StatusBadge value={priority} label={`${priority} Priority`} showDot />
                <span className="text-xs text-slate-500 tabular-nums">
                  {items.length} {items.length === 1 ? "question" : "questions"}
                </span>
              </div>

              <div className="space-y-3">
                {items.map((q) => {
                  const isEditing = editingId === q.id;
                  return (
                    <article
                      key={q.id}
                      className={`rounded-xl border border-slate-200 border-l-4 bg-white p-4 shadow-xs ${
                        PRIORITY_GROUP_ACCENT[priority] || "border-l-slate-300"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-slate-500">
                            {q.id}
                          </span>
                          <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                            {formatCategoryLabel(q.category)}
                          </span>
                          <StatusBadge value={q.status} size="xs" />
                        </div>

                        {!isEditing && (
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => startEdit(q)}
                              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                            >
                              <EditIcon className="h-3 w-3" />
                              <span>Edit</span>
                            </button>
                            <CopyButton
                              text={q.question}
                              onCopy={onCopy}
                              size="xs"
                              ariaLabel={`Copy question ${q.id}`}
                            />
                          </div>
                        )}
                      </div>

                      {isEditing ? (
                        <div className="mt-3 space-y-3">
                          <div>
                            <label
                              htmlFor={`edit-q-${q.id}`}
                              className="sr-only"
                            >
                              Edit question {q.id}
                            </label>
                            <textarea
                              id={`edit-q-${q.id}`}
                              rows={3}
                              value={draftText}
                              onChange={(e) => {
                                setDraftText(e.target.value);
                                if (draftError) setDraftError("");
                              }}
                              className="w-full rounded-lg border border-indigo-300 bg-white px-3 py-2 text-sm leading-relaxed text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
                            />
                            {draftError && (
                              <p className="mt-1 text-xs text-rose-700">
                                {draftError}
                              </p>
                            )}
                          </div>

                          <div className="flex flex-wrap items-center justify-between gap-3">
                            <div className="flex items-center gap-2">
                              <label
                                htmlFor={`status-q-${q.id}`}
                                className="text-xs font-medium text-slate-600"
                              >
                                Status:
                              </label>
                              <select
                                id={`status-q-${q.id}`}
                                value={draftStatus}
                                onChange={(e) => setDraftStatus(e.target.value)}
                                className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
                              >
                                <option value="Open">Open</option>
                                <option value="Answered">Answered</option>
                                <option value="Deferred">Deferred</option>
                              </select>
                            </div>

                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={cancelEdit}
                                className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                              >
                                Cancel
                              </button>
                              <button
                                type="button"
                                onClick={() => saveEdit(q)}
                                className="rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                              >
                                Save changes
                              </button>
                            </div>
                          </div>
                        </div>
                      ) : (
                        <>
                          <p className="mt-2.5 text-sm leading-relaxed text-slate-900">
                            {q.question}
                          </p>
                          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
                            <span>
                              <strong className="font-medium text-slate-700">
                                Why it matters:
                              </strong>{" "}
                              {q.reason}
                            </span>
                            {q.requirement_ids.length > 0 && (
                              <div className="flex flex-wrap items-center gap-1">
                                {q.requirement_ids.map((reqId) => (
                                  <button
                                    key={reqId}
                                    type="button"
                                    onClick={() => onJumpToRequirement(reqId)}
                                    className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[11px] font-medium text-indigo-700 hover:border-indigo-300 hover:bg-indigo-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                                  >
                                    {reqId}
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>
                        </>
                      )}
                    </article>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
