import { useMemo, useState } from "react";
import {
  AlertTriangleIcon,
  CheckCircleIcon,
  GitCompareIcon,
  InfoIcon,
  QuoteIcon,
  SearchIcon,
  ShieldCheckIcon,
  XCircleIcon,
} from "./Icons.jsx";
import { EmptyState } from "./StateBanner.jsx";
import StatusBadge, { formatCategoryLabel } from "./StatusBadge.jsx";

const STATUS_FILTERS = ["All", "Confirmed", "Unclear", "Missing"];

/**
 * Requirements, evidence verification, and contradictions tab (Owner: Durga).
 * Strictly uses schema fields: category, description, status, evidence,
 * verification, clarification_needed, and edit_provenance (no title field).
 */
export default function RequirementsTab({
  requirements,
  contradictions,
  activeSelection,
  onSelectEvidence,
}) {
  const [statusFilter, setStatusFilter] = useState("All");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [query, setQuery] = useState("");

  const counts = useMemo(
    () =>
      requirements.reduce(
        (acc, req) => {
          acc.All += 1;
          acc[req.status] = (acc[req.status] || 0) + 1;
          return acc;
        },
        { All: 0, Confirmed: 0, Unclear: 0, Missing: 0 }
      ),
    [requirements]
  );

  const categories = useMemo(() => {
    const set = new Set(requirements.map((r) => r.category));
    return Array.from(set).sort();
  }, [requirements]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return requirements.filter((req) => {
      if (statusFilter !== "All" && req.status !== statusFilter) return false;
      if (categoryFilter !== "all" && req.category !== categoryFilter) {
        return false;
      }
      if (!q) return true;
      const inQuotes = req.evidence.some((ev) =>
        ev.quote.toLowerCase().includes(q)
      );
      return (
        req.id.toLowerCase().includes(q) ||
        req.category.toLowerCase().includes(q) ||
        formatCategoryLabel(req.category).toLowerCase().includes(q) ||
        req.description.toLowerCase().includes(q) ||
        inQuotes
      );
    });
  }, [requirements, statusFilter, categoryFilter, query]);

  const linkedContradictionsByReq = useMemo(() => {
    const map = {};
    for (const con of contradictions) {
      for (const reqId of con.requirement_ids) {
        if (!map[reqId]) map[reqId] = [];
        map[reqId].push(con.id);
      }
    }
    return map;
  }, [contradictions]);

  return (
    <div className="space-y-6">
      {/* Contradictions surfaced prominently when present */}
      {contradictions.length > 0 && (
        <section
          aria-label="Detected contradictions"
          className="rounded-xl border border-rose-200 bg-rose-50/40 p-4 sm:p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <GitCompareIcon className="h-4 w-4 text-rose-700" />
              <h2 className="text-sm font-semibold text-rose-950">
                Conflicting Statements &amp; Contradictions (
                {contradictions.length})
              </h2>
            </div>
            <span className="text-xs text-rose-800">
              Requires client clarification before scheduling
            </span>
          </div>

          <div className="mt-3 space-y-3">
            {contradictions.map((con) => {
              const isSelected =
                activeSelection?.type === "contradiction" &&
                activeSelection.id === con.id;
              return (
                <article
                  key={con.id}
                  className={`rounded-lg border bg-white p-4 transition-colors ${
                    isSelected
                      ? "border-rose-400 ring-2 ring-rose-200"
                      : "border-rose-200"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-slate-700">
                        {con.id}
                      </span>
                      <StatusBadge value={con.severity} size="xs" showDot />
                      <StatusBadge value={con.resolution_status} size="xs" />
                      {!con.verified && (
                        <StatusBadge
                          value="Unclear"
                          label="Unverified conflict"
                          size="xs"
                        />
                      )}
                      {con.verified && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700">
                          <CheckCircleIcon className="h-3.5 w-3.5" />
                          Verified
                        </span>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        onSelectEvidence({
                          type: "contradiction",
                          id: con.id,
                          quoteIndex: 0,
                        })
                      }
                      className="rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-800 transition-colors hover:bg-rose-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
                    >
                      Highlight conflict
                    </button>
                  </div>

                  <p className="mt-2 text-sm text-slate-800">
                    {con.description}
                  </p>

                  {con.evidence.length > 0 && (
                    <div className="mt-3 grid gap-2 sm:grid-cols-2">
                      {con.evidence.map((ev, idx) => (
                        <button
                          key={`${con.id}-ev-${idx}-${ev.start_char}`}
                          type="button"
                          onClick={() =>
                            onSelectEvidence({
                              type: "contradiction",
                              id: con.id,
                              quoteIndex: idx,
                            })
                          }
                          className="group rounded-md border border-rose-200/80 bg-rose-50/40 px-3 py-2 text-left transition-colors hover:border-rose-300 hover:bg-rose-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
                        >
                          <div className="flex items-center justify-between gap-2 text-[11px] text-rose-700">
                            <span className="font-medium">
                              Statement {idx + 1}
                              {ev.line_number ? ` · Line ${ev.line_number}` : ""}
                            </span>
                            <span className="tabular-nums opacity-75">
                              {ev.start_char}–{ev.end_char}
                            </span>
                          </div>
                          <p className="mt-1 text-xs leading-relaxed text-slate-800">
                            “{ev.quote}”
                          </p>
                        </button>
                      ))}
                    </div>
                  )}

                  <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                    <span>Linked requirements:</span>
                    {con.requirement_ids.map((reqId) => (
                      <button
                        key={reqId}
                        type="button"
                        onClick={() =>
                          onSelectEvidence({
                            type: "requirement",
                            id: reqId,
                            quoteIndex: 0,
                          })
                        }
                        className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono font-medium text-slate-700 hover:border-indigo-300 hover:text-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                      >
                        {reqId}
                      </button>
                    ))}
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {/* Exact-match caveat note */}
      <div className="flex items-start gap-2.5 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600">
        <InfoIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-600" />
        <p>
          <strong className="font-medium text-slate-800">
            Evidence verification note:
          </strong>{" "}
          Exact quotation matching confirms verbatim string presence only and
          does not prove semantic correctness. Review flagged items where{" "}
          <span className="font-medium text-slate-800">
            semantic review is pending
          </span>
          .
        </p>
      </div>

      {/* Filters toolbar */}
      <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs sm:flex-row sm:items-center sm:justify-between">
        <div
          role="group"
          aria-label="Filter requirements by status"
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

        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <div className="relative">
            <SearchIcon className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search requirements…"
              aria-label="Search requirements or quotes"
              className="w-full rounded-lg border border-slate-200 bg-slate-50 py-1.5 pl-8 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-200 sm:w-56"
            />
          </div>

          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            aria-label="Filter requirements by category"
            className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-200"
          >
            <option value="all">All categories</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {formatCategoryLabel(cat)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Requirement cards */}
      {filtered.length === 0 ? (
        <EmptyState
          icon={SearchIcon}
          title="No matching requirements"
          description="Try clearing your search query or switching status and category filters."
          action={
            <button
              type="button"
              onClick={() => {
                setStatusFilter("All");
                setCategoryFilter("all");
                setQuery("");
              }}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
            >
              Reset filters
            </button>
          }
        />
      ) : (
        <div className="space-y-3">
          {filtered.map((req) => {
            const isSelected =
              activeSelection?.type === "requirement" &&
              activeSelection.id === req.id;
            const conflictIds = linkedContradictionsByReq[req.id] || [];
            const isUnsupported =
              req.status !== "Missing" &&
              (req.evidence.length === 0 ||
                !req.verification?.quote_matched_exactly);
            const semanticUnverified =
              req.status !== "Missing" && !req.verification?.semantic_verified;

            return (
              <article
                key={req.id}
                className={`rounded-xl border bg-white p-4 shadow-xs transition-colors sm:p-5 ${
                  isSelected
                    ? "border-indigo-400 ring-2 ring-indigo-100"
                    : "border-slate-200 hover:border-slate-300"
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-slate-500">
                      {req.id}
                    </span>
                    <StatusBadge value={req.status} showDot />
                    <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-700">
                      {formatCategoryLabel(req.category)}
                    </span>
                    {req.edit_provenance?.source === "manual_edit" && (
                      <StatusBadge value="manual_edit" size="xs" />
                    )}
                    {conflictIds.length > 0 && (
                      <StatusBadge
                        value="Critical"
                        label={`Conflict (${conflictIds.join(", ")})`}
                        size="xs"
                      />
                    )}
                  </div>

                  {req.evidence.length > 0 && (
                    <button
                      type="button"
                      onClick={() =>
                        onSelectEvidence({
                          type: "requirement",
                          id: req.id,
                          quoteIndex: 0,
                        })
                      }
                      className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-indigo-700 transition-colors hover:border-indigo-300 hover:bg-indigo-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                    >
                      Highlight in source
                    </button>
                  )}
                </div>

                {/* Schema uses category + description */}
                <p className="mt-2.5 text-sm leading-relaxed text-slate-900">
                  {req.description}
                </p>

                {/* Verification status row for non-missing requirements */}
                {req.status !== "Missing" && (
                  <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px]">
                    {req.verification?.quote_matched_exactly ? (
                      <span className="inline-flex items-center gap-1 rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-medium text-emerald-800">
                        <ShieldCheckIcon className="h-3 w-3" />
                        Exact quote matched
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded border border-rose-200 bg-rose-50 px-2 py-0.5 font-medium text-rose-800">
                        <XCircleIcon className="h-3 w-3" />
                        Quote not matched verbatim
                      </span>
                    )}

                    {semanticUnverified ? (
                      <span className="inline-flex items-center gap-1 rounded border border-amber-200 bg-amber-50 px-2 py-0.5 font-medium text-amber-800">
                        <AlertTriangleIcon className="h-3 w-3" />
                        Semantic verification pending
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-medium text-slate-700">
                        <CheckCircleIcon className="h-3 w-3 text-emerald-600" />
                        Semantically verified
                      </span>
                    )}
                  </div>
                )}

                {/* Unsupported evidence warning */}
                {isUnsupported && (
                  <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-900">
                    <strong className="font-semibold">
                      Unsupported evidence:
                    </strong>{" "}
                    This requirement lacks a verified verbatim quotation from
                    the original request and should not be treated as confirmed
                    scope without manual review.
                  </div>
                )}

                {/* Supporting quotations */}
                {req.evidence.length > 0 ? (
                  <div className="mt-3 space-y-2">
                    {req.evidence.map((ev, idx) => {
                      const isQuoteFocused =
                        isSelected && activeSelection?.quoteIndex === idx;
                      return (
                        <button
                          key={`${req.id}-ev-${idx}-${ev.start_char}-${ev.end_char}`}
                          type="button"
                          onClick={() =>
                            onSelectEvidence({
                              type: "requirement",
                              id: req.id,
                              quoteIndex: idx,
                            })
                          }
                          className={`flex w-full items-start gap-2.5 rounded-lg border px-3 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
                            isQuoteFocused
                              ? "border-indigo-400 bg-indigo-50"
                              : "border-slate-200 bg-slate-50/70 hover:border-indigo-300 hover:bg-indigo-50/50"
                          }`}
                        >
                          <QuoteIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-500" />
                          <div className="min-w-0 flex-1">
                            <p className="text-xs leading-relaxed text-slate-800">
                              “{ev.quote}”
                            </p>
                            <p className="mt-1 text-[11px] text-slate-500 tabular-nums">
                              {ev.line_number ? `Line ${ev.line_number} · ` : ""}
                              Chars {ev.start_char}–{ev.end_char}
                              {req.evidence.length > 1
                                ? ` · Quote ${idx + 1} of ${req.evidence.length}`
                                : ""}
                            </p>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <div className="mt-3 flex items-start gap-2 rounded-lg border border-dashed border-rose-200 bg-rose-50/50 px-3 py-2 text-xs text-rose-900">
                    <XCircleIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-600" />
                    <p>
                      <strong className="font-semibold">
                        Not provided in client request.
                      </strong>{" "}
                      No supporting statement exists in the original text for
                      this requirement.
                    </p>
                  </div>
                )}

                {/* Flagged reason & clarification hint */}
                {(req.verification?.flagged_reason ||
                  req.clarification_needed) && (
                  <div className="mt-3 space-y-1 border-t border-slate-100 pt-2.5 text-xs">
                    {req.verification?.flagged_reason && (
                      <p className="text-slate-600">
                        <span className="font-medium text-slate-700">
                          Review note:
                        </span>{" "}
                        {req.verification.flagged_reason}
                      </p>
                    )}
                    {req.clarification_needed && (
                      <p className="text-indigo-800">
                        <span className="font-medium">Clarification needed:</span>{" "}
                        {req.clarification_needed}
                      </p>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
