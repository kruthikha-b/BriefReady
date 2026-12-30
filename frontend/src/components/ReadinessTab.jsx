import { useState } from "react";
import {
  AlertTriangleIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  InfoIcon,
  XCircleIcon,
} from "./Icons.jsx";
import { EmptyState } from "./StateBanner.jsx";
import StatusBadge, { formatCategoryLabel } from "./StatusBadge.jsx";
import { cleanClientReason, stripInternalIds } from "../utils/briefFormatters.js";

function getScoreBarClass(score) {
  if (score >= 80) return "bg-emerald-600";
  if (score >= 40) return "bg-amber-500";
  return "bg-rose-600";
}

function getRingStroke(score) {
  if (score >= 80) return "#059669";
  if (score >= 40) return "#d97706";
  return "#e11d48";
}

function readableCounts(item) {
  const parts = [];
  if (item.confirmed_count > 0) parts.push(`${item.confirmed_count} confirmed`);
  if (item.unclear_count > 0) parts.push(`${item.unclear_count} unclear`);
  if (item.missing_count > 0) parts.push(`${item.missing_count} missing`);
  return parts.length > 0 ? parts.join(", ") : "No items yet";
}

/**
 * Readiness & Risks tab ordered by priority:
 * 1. Readiness score & short explanation
 * 2. Critical blockers (compact, prominent)
 * 3. Project risks (compact, deduplicated)
 * 4. Collapsible detailed completeness breakdown (applicable only by default)
 */
export default function ReadinessTab({
  readiness,
  applicableDimensions,
  criticalBlockers,
  risks,
  pendingDecisions,
  requirements,
  onJumpToRequirement,
}) {
  const [breakdownOpen, setBreakdownOpen] = useState(false);
  const [showExcluded, setShowExcluded] = useState(false);

  const score = Math.max(0, Math.min(100, Number(readiness?.score ?? 0)));
  const radius = 34;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference - (score / 100) * circumference;

  const dimensionReasons = applicableDimensions.reduce((acc, dim) => {
    acc[dim.key] = dim.reason;
    return acc;
  }, {});

  const confirmedCount = requirements.filter((r) => r.status === "Confirmed").length;
  const unclearCount = requirements.filter((r) => r.status === "Unclear").length;
  const missingCount = requirements.filter((r) => r.status === "Missing").length;

  const applicableRows = (readiness.breakdown || []).filter((item) => item.applicable);
  const excludedRows = (readiness.breakdown || []).filter((item) => !item.applicable);

  return (
    <div className="space-y-5">
      {/* 1. Readiness score & short explanation */}
      <section
        aria-label="Readiness score"
        className="rounded-xl border border-slate-200 bg-white p-5"
      >
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
          <div className="relative h-20 w-20 shrink-0">
            <svg
              viewBox="0 0 88 88"
              className="h-20 w-20 -rotate-90"
              role="img"
              aria-label={`Requirement completeness ${Math.round(score)} percent`}
            >
              <circle
                cx="44"
                cy="44"
                r={radius}
                fill="none"
                stroke="#e2e8f0"
                strokeWidth="7"
              />
              <circle
                cx="44"
                cy="44"
                r={radius}
                fill="none"
                stroke={getRingStroke(score)}
                strokeWidth="7"
                strokeLinecap="round"
                strokeDasharray={circumference}
                strokeDashoffset={dashOffset}
              />
            </svg>
            <div className="absolute inset-0 flex items-center justify-center">
              <span className="text-lg font-semibold text-[#101830] tabular-nums">
                {Math.round(score)}%
              </span>
            </div>
          </div>

          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-semibold text-[#101830]">
                Requirement Completeness
              </h2>
              <StatusBadge value={readiness.level} showDot size="xs" />
            </div>

            <p className="mt-1 text-sm text-slate-700">
              {confirmedCount} confirmed · {unclearCount} unclear · {missingCount} missing
              {pendingDecisions.length > 0
                ? ` · ${pendingDecisions.length} pending decision${
                    pendingDecisions.length === 1 ? "" : "s"
                  }`
                : ""}
            </p>

            <p className="mt-1.5 flex items-start gap-1.5 text-xs text-slate-500">
              <InfoIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
              <span>
                Measures how completely applicable requirements are specified,
                not a guarantee of project success.
              </span>
            </p>
          </div>
        </div>
      </section>

      {/* 2. Critical Blockers */}
      <section aria-label="Critical blockers" className="space-y-2.5">
        <div className="flex items-center gap-2">
          <XCircleIcon className="h-4 w-4 text-rose-600" />
          <h2 className="text-sm font-semibold text-[#101830]">
            Critical blockers ({criticalBlockers.length})
          </h2>
        </div>

        {criticalBlockers.length === 0 ? (
          <EmptyState
            icon={CheckCircleIcon}
            title="No critical blockers"
            description="No blocking gaps or conflicts were identified."
          />
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {criticalBlockers.map((blocker) => (
              <article
                key={blocker.id}
                className="rounded-xl border border-rose-200/90 bg-white p-3.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-rose-800">
                    {formatCategoryLabel(blocker.category)}
                  </span>
                  {blocker.requirement_id && (
                    <button
                      type="button"
                      onClick={() => onJumpToRequirement(blocker.requirement_id)}
                      className="text-xs font-medium text-[#5448B8] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
                    >
                      View source
                    </button>
                  )}
                </div>
                <p className="mt-1 text-sm font-medium text-[#101830]">
                  {stripInternalIds(blocker.description)}
                </p>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">
                  <strong className="font-medium text-slate-800">
                    Why it matters:
                  </strong>{" "}
                  {cleanClientReason(blocker.impact)}
                </p>
              </article>
            ))}
          </div>
        )}
      </section>

      {/* 3. Project Risks */}
      <section aria-label="Project risks" className="space-y-2.5">
        <div className="flex items-center gap-2">
          <AlertTriangleIcon className="h-4 w-4 text-amber-600" />
          <h2 className="text-sm font-semibold text-[#101830]">
            Project risks ({risks.length})
          </h2>
        </div>

        {risks.length === 0 ? (
          <EmptyState
            icon={CheckCircleIcon}
            title="No project risks flagged"
            description="No major schedule, budget, scope, or dependency risks were surfaced."
          />
        ) : (
          <div className="divide-y divide-slate-100 overflow-hidden rounded-xl border border-slate-200 bg-white">
            {risks.map((risk) => (
              <div key={risk.id} className="px-4 py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <StatusBadge value={risk.severity} size="xs" showDot />
                    <span className="text-xs font-medium text-slate-600">
                      {formatCategoryLabel(risk.category)}
                    </span>
                  </div>
                  {risk.requirement_ids.length > 0 && (
                    <button
                      type="button"
                      onClick={() => onJumpToRequirement(risk.requirement_ids[0])}
                      className="text-xs font-medium text-[#5448B8] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
                    >
                      View source
                    </button>
                  )}
                </div>
                <p className="mt-1.5 text-sm text-[#101830]">
                  {stripInternalIds(risk.description)}
                </p>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">
                  <strong className="font-medium text-slate-800">
                    What to clarify:
                  </strong>{" "}
                  {cleanClientReason(risk.mitigation)}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* 4. Collapsible detailed completeness breakdown */}
      <section
        aria-label="Detailed completeness breakdown"
        className="overflow-hidden rounded-xl border border-slate-200 bg-white"
      >
        <button
          type="button"
          aria-expanded={breakdownOpen}
          onClick={() => setBreakdownOpen((prev) => !prev)}
          className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#5448B8]"
        >
          <div>
            <h2 className="text-sm font-semibold text-[#101830]">
              Detailed completeness breakdown ({applicableRows.length} applicable areas)
            </h2>
            <p className="text-xs text-slate-500">
              {breakdownOpen
                ? "Hide per-area progress bars and excluded dimensions"
                : "Expand to inspect progress for each applicable project area"}
            </p>
          </div>
          <ChevronDownIcon
            className={`h-4 w-4 shrink-0 text-slate-500 transition-transform ${
              breakdownOpen ? "rotate-180" : ""
            }`}
          />
        </button>

        {breakdownOpen && (
          <div className="border-t border-slate-100 px-4 pb-4 pt-2">
            {applicableRows.length === 0 ? (
              <p className="py-3 text-xs text-slate-500">
                No applicable breakdown areas returned.
              </p>
            ) : (
              <div className="divide-y divide-slate-100">
                {applicableRows.map((item) => {
                  const dimScore = Math.max(0, Math.min(100, item.score));
                  return (
                    <div
                      key={item.dimension}
                      className="grid gap-2 py-2.5 sm:grid-cols-12 sm:items-center sm:gap-4"
                    >
                      <div className="min-w-0 sm:col-span-5">
                        <span className="text-sm font-medium text-[#101830]">
                          {formatCategoryLabel(item.dimension) || item.label}
                        </span>
                        <span className="block text-xs text-slate-500">
                          {readableCounts(item)}
                        </span>
                      </div>

                      <div className="sm:col-span-5">
                        <div
                          className="h-2 w-full overflow-hidden rounded-full bg-slate-100"
                          role="progressbar"
                          aria-valuenow={Math.round(dimScore)}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-label={`${formatCategoryLabel(item.dimension)} completeness`}
                        >
                          <div
                            className={`h-full rounded-full transition-all ${getScoreBarClass(
                              dimScore
                            )}`}
                            style={{ width: `${dimScore}%` }}
                          />
                        </div>
                      </div>

                      <div className="text-right text-sm font-semibold text-[#101830] tabular-nums sm:col-span-2">
                        {Math.round(dimScore)}%
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {excludedRows.length > 0 && (
              <div className="mt-3 border-t border-slate-100 pt-3">
                <button
                  type="button"
                  aria-expanded={showExcluded}
                  onClick={() => setShowExcluded((prev) => !prev)}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-[#101830] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
                >
                  <ChevronDownIcon
                    className={`h-3.5 w-3.5 transition-transform ${
                      showExcluded ? "rotate-180" : ""
                    }`}
                  />
                  <span>Excluded from assessment ({excludedRows.length})</span>
                </button>

                {showExcluded && (
                  <ul className="mt-2.5 space-y-1.5">
                    {excludedRows.map((item) => (
                      <li
                        key={item.dimension}
                        className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
                      >
                        <span className="font-medium text-[#101830]">
                          {formatCategoryLabel(item.dimension) || item.label}
                        </span>
                        <p className="mt-0.5 text-slate-600">
                          {dimensionReasons[item.dimension] ||
                            "Optional or review-only step; excluded from completeness scoring."}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
