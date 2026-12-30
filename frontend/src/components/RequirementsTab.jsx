import { useMemo, useState } from "react";
import {
  AlertTriangleIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  GitCompareIcon,
  InfoIcon,
  SearchIcon,
  XCircleIcon,
} from "./Icons.jsx";
import { EmptyState } from "./StateBanner.jsx";
import StatusBadge, { formatCategoryLabel } from "./StatusBadge.jsx";
import {
  cleanClientReason,
  getDisplayMissingExplanation,
  stripInternalIds,
} from "../utils/briefFormatters.js";

/**
 * Requirements tab organised into three clean, collapsible grouped sections:
 * 1. Confirmed Requirements
 * 2. Unclear Requirements
 * 3. Missing Decisions
 *
 * Keeps technical IDs, offsets, hashes, and diagnostics out of the normal UI
 * while surfacing real evidence warnings wherever a quote is unsupported or conflicted.
 */
export default function RequirementsTab({
  requirements,
  contradictions,
  activeSelection,
  onSelectEvidence,
}) {
  const [query, setQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [openGroups, setOpenGroups] = useState({
    Confirmed: true,
    Unclear: true,
    Missing: true,
  });

  const categories = useMemo(() => {
    const set = new Set(requirements.map((r) => r.category));
    return Array.from(set).sort((a, b) =>
      formatCategoryLabel(a).localeCompare(formatCategoryLabel(b))
    );
  }, [requirements]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return requirements.filter((req) => {
      if (categoryFilter !== "all" && req.category !== categoryFilter) {
        return false;
      }
      if (!q) return true;
      const inQuotes = req.evidence.some((ev) =>
        ev.quote.toLowerCase().includes(q)
      );
      return (
        formatCategoryLabel(req.category).toLowerCase().includes(q) ||
        req.description.toLowerCase().includes(q) ||
        inQuotes
      );
    });
  }, [requirements, categoryFilter, query]);

  const grouped = useMemo(
    () => ({
      Confirmed: filtered.filter((r) => r.status === "Confirmed"),
      Unclear: filtered.filter((r) => r.status === "Unclear"),
      Missing: filtered.filter((r) => r.status === "Missing"),
    }),
    [filtered]
  );

  const openConflictReqIds = useMemo(() => {
    const ids = new Set();
    for (const con of contradictions) {
      if (con.resolution_status === "Resolved") continue;
      for (const rid of con.requirement_ids) ids.add(rid);
    }
    return ids;
  }, [contradictions]);

  function toggleGroup(status) {
    setOpenGroups((prev) => ({ ...prev, [status]: !prev[status] }));
  }

  const groupMeta = [
    {
      key: "Confirmed",
      title: "Confirmed Requirements",
      subtitle: "Explicitly stated and supported by client wording.",
      Icon: CheckCircleIcon,
      headerBg: "bg-emerald-50/70",
      border: "border-emerald-200/80",
      accentText: "text-emerald-800",
      iconColor: "text-emerald-600",
      countBadge: "bg-emerald-100 text-emerald-800",
    },
    {
      key: "Unclear",
      title: "Unclear Requirements",
      subtitle: "Mentioned in the request, but vague or needing clarification.",
      Icon: AlertTriangleIcon,
      headerBg: "bg-amber-50/70",
      border: "border-amber-200/80",
      accentText: "text-amber-900",
      iconColor: "text-amber-600",
      countBadge: "bg-amber-100 text-amber-800",
    },
    {
      key: "Missing",
      title: "Missing Decisions",
      subtitle: "Not yet specified and needed before finalising scope.",
      Icon: XCircleIcon,
      headerBg: "bg-rose-50/60",
      border: "border-rose-200/80",
      accentText: "text-rose-900",
      iconColor: "text-rose-600",
      countBadge: "bg-rose-100 text-rose-800",
    },
  ];

  return (
    <div className="space-y-4">
      {/* Conflicting statements summary */}
      {contradictions.length > 0 && (
        <section
          aria-label="Conflicting statements"
          className="rounded-xl border border-rose-200 bg-rose-50/40 p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <GitCompareIcon className="h-4 w-4 text-rose-700" />
              <h2 className="text-sm font-semibold text-rose-950">
                Conflicting statements ({contradictions.length})
              </h2>
            </div>
            <span className="text-xs text-rose-800">
              Needs client confirmation
            </span>
          </div>

          <div className="mt-2.5 space-y-2">
            {contradictions.map((con) => {
              const isSelected =
                activeSelection?.type === "contradiction" &&
                activeSelection.id === con.id;
              return (
                <div
                  key={con.id}
                  className={`rounded-lg border bg-white px-3.5 py-2.5 ${
                    isSelected
                      ? "border-rose-400 ring-2 ring-rose-100"
                      : "border-rose-200"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <StatusBadge value={con.severity} size="xs" showDot />
                      <span className="text-sm text-[#101830]">
                        {stripInternalIds(con.description)}
                      </span>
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
                      className="shrink-0 text-xs font-medium text-rose-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
                    >
                      View source
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Single concise evidence explanation + search/area filter */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="flex items-start gap-2 text-xs text-slate-600">
          <InfoIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#5448B8]" />
          <span>
            Quotations are checked against the original request; please review
            AI interpretations before confirming scope.
          </span>
        </p>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <div className="relative">
            <SearchIcon className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search requirements…"
              aria-label="Search requirements or quotes"
              className="w-48 rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs text-[#101830] placeholder:text-slate-400 focus:border-[#5448B8] focus:outline-none focus:ring-2 focus:ring-[#5448B8]/15"
            />
          </div>

          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            aria-label="Filter by project area"
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-[#101830] focus:border-[#5448B8] focus:outline-none focus:ring-2 focus:ring-[#5448B8]/15"
          >
            <option value="all">All areas</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {formatCategoryLabel(cat)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          icon={SearchIcon}
          title="No matching requirements"
          description="Try clearing your search or selecting another project area."
          action={
            <button
              type="button"
              onClick={() => {
                setQuery("");
                setCategoryFilter("all");
              }}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Reset filters
            </button>
          }
        />
      ) : (
        <div className="space-y-4">
          {groupMeta.map(
            ({
              key,
              title,
              subtitle,
              Icon,
              headerBg,
              border,
              accentText,
              iconColor,
              countBadge,
            }) => {
              const items = grouped[key];
              const isOpen = openGroups[key];

              return (
                <section
                  key={key}
                  aria-label={title}
                  className={`overflow-hidden rounded-xl border bg-white ${border}`}
                >
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    onClick={() => toggleGroup(key)}
                    className={`flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#5448B8] ${headerBg}`}
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      <Icon className={`h-4 w-4 shrink-0 ${iconColor}`} />
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <h2 className={`text-sm font-semibold ${accentText}`}>
                            {title}
                          </h2>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums ${countBadge}`}
                          >
                            {items.length}
                          </span>
                        </div>
                        <p className="hidden text-xs text-slate-600 sm:block">
                          {subtitle}
                        </p>
                      </div>
                    </div>
                    <ChevronDownIcon
                      className={`h-4 w-4 shrink-0 text-slate-500 transition-transform ${
                        isOpen ? "rotate-180" : ""
                      }`}
                    />
                  </button>

                  {isOpen && (
                    <div className="divide-y divide-slate-100">
                      {items.length === 0 ? (
                        <p className="px-4 py-3 text-xs text-slate-500">
                          None in this view.
                        </p>
                      ) : (
                        items.map((req) => {
                          const isSelected =
                            activeSelection?.type === "requirement" &&
                            activeSelection.id === req.id;
                          const hasEvidenceProblem =
                            req.status !== "Missing" &&
                            (req.evidence.length === 0 ||
                              !req.verification?.quote_matched_exactly);
                          const hasConflict = openConflictReqIds.has(req.id);
                          const isPartialContext = req.description
                            .toLowerCase()
                            .startsWith("partially covered by ");
                          const isManual =
                            req.edit_provenance?.source === "manual_edit";
                          const cleanFlag = req.verification?.flagged_reason
                            ? cleanClientReason(req.verification.flagged_reason)
                            : "";
                          const cleanClarification = req.clarification_needed
                            ? stripInternalIds(req.clarification_needed)
                            : "";

                          return (
                            <div
                              key={req.id}
                              className={`px-4 py-3 transition-colors ${
                                isSelected ? "bg-[#5448B8]/[0.05]" : "hover:bg-slate-50/70"
                              }`}
                            >
                              <div className="flex flex-wrap items-start justify-between gap-2">
                                <div className="min-w-0 flex-1">
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span className="text-[11px] font-medium uppercase tracking-wide text-slate-500">
                                      {formatCategoryLabel(req.category)}
                                    </span>
                                    {isManual && (
                                      <StatusBadge
                                        value="manual_edit"
                                        label="Edited"
                                        size="xs"
                                      />
                                    )}
                                    {hasConflict && (
                                      <StatusBadge
                                        value="Critical"
                                        label="Needs resolution"
                                        size="xs"
                                      />
                                    )}
                                  </div>

                                  <p className="mt-1 text-sm leading-relaxed text-[#101830]">
                                    {req.status === "Missing"
                                      ? getDisplayMissingExplanation(req)
                                      : stripInternalIds(req.description)}
                                  </p>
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
                                    className="shrink-0 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-[#5448B8] transition-colors hover:border-[#5448B8]/40 hover:bg-[#5448B8]/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
                                  >
                                    View source
                                  </button>
                                )}
                              </div>

                              {/* Supporting quotation(s) — never rendered for Missing */}
                              {req.status !== "Missing" && req.evidence.length > 0 && (
                                <div className="mt-2 space-y-1">
                                  {isPartialContext && (
                                    <p className="text-[11px] font-medium text-slate-500">
                                      Related wording in the request (does not cover the full decision):
                                    </p>
                                  )}
                                  {req.evidence.map((ev, idx) => (
                                    <button
                                      key={`${req.id}-ev-${idx}-${ev.start_char}`}
                                      type="button"
                                      onClick={() =>
                                        onSelectEvidence({
                                          type: "requirement",
                                          id: req.id,
                                          quoteIndex: idx,
                                        })
                                      }
                                      className="block w-full border-l-2 border-[#5448B8]/35 bg-slate-50/70 px-3 py-1.5 text-left text-xs leading-relaxed text-slate-700 transition-colors hover:border-[#5448B8] hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
                                    >
                                      “{ev.quote}”
                                    </button>
                                  ))}
                                </div>
                              )}

                              {/* Warning ONLY when a specific requirement has an evidence issue */}
                              {hasEvidenceProblem && (
                                <p className="mt-2 flex items-start gap-1.5 rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs text-rose-900">
                                  <AlertTriangleIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-600" />
                                  <span>
                                    Supporting quotation could not be confirmed
                                    verbatim in the request. Review the original
                                    text before treating this as confirmed.
                                  </span>
                                </p>
                              )}

                              {/* Unclear explanation & specific clarification */}
                              {req.status === "Unclear" && (cleanFlag || cleanClarification) && (
                                <div className="mt-2 space-y-0.5 text-xs">
                                  {cleanFlag && (
                                    <p className="text-slate-600">{cleanFlag}</p>
                                  )}
                                  {cleanClarification && (
                                    <p className="text-[#5448B8]">
                                      <span className="font-medium">
                                        To clarify:
                                      </span>{" "}
                                      {cleanClarification}
                                    </p>
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        })
                      )}
                    </div>
                  )}
                </section>
              );
            }
          )}
        </div>
      )}
    </div>
  );
}
