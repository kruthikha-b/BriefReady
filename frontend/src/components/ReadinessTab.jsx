import {
  AlertTriangleIcon,
  CheckCircleIcon,
  InfoIcon,
  XCircleIcon,
} from "./Icons.jsx";
import { EmptyState } from "./StateBanner.jsx";
import StatusBadge, { formatCategoryLabel } from "./StatusBadge.jsx";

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

/**
 * ScopeLens readiness completeness, blockers, and risk visualisation (Owner: Durga).
 * All figures are derived dynamically from the API response—never hardcoded.
 */
export default function ReadinessTab({
  readiness,
  applicableDimensions,
  criticalBlockers,
  risks,
  pendingDecisions,
  confirmedDeliverables,
  requirements,
  onJumpToRequirement,
}) {
  const score = Math.max(0, Math.min(100, Number(readiness?.score ?? 0)));
  const radius = 38;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference - (score / 100) * circumference;

  const dimensionReasons = applicableDimensions.reduce((acc, dim) => {
    acc[dim.key] = dim.reason;
    return acc;
  }, {});

  const resolvedCount = requirements.filter((r) => r.status === "Confirmed").length;
  const unclearCount = requirements.filter((r) => r.status === "Unclear").length;
  const missingCount = requirements.filter((r) => r.status === "Missing").length;
  const totalReqs = requirements.length;

  return (
    <div className="space-y-6">
      {/* ScopeLens Readiness Summary */}
      <section
        aria-label="Readiness completeness score"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:p-6"
      >
        <div className="flex flex-col gap-6 md:flex-row md:items-center">
          {/* Score ring */}
          <div className="flex shrink-0 items-center gap-4">
            <div className="relative h-24 w-24">
              <svg
                viewBox="0 0 96 96"
                className="h-24 w-24 -rotate-90"
                role="img"
                aria-label={`Requirement completeness score ${score.toFixed(1)} out of 100`}
              >
                <circle
                  cx="48"
                  cy="48"
                  r={radius}
                  fill="none"
                  stroke="#e2e8f0"
                  strokeWidth="8"
                />
                <circle
                  cx="48"
                  cy="48"
                  r={radius}
                  fill="none"
                  stroke={getRingStroke(score)}
                  strokeWidth="8"
                  strokeLinecap="round"
                  strokeDasharray={circumference}
                  strokeDashoffset={dashOffset}
                />
              </svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center">
                <span className="text-xl font-bold text-slate-900 tabular-nums">
                  {score.toFixed(1)}
                </span>
                <span className="text-[10px] font-medium text-slate-500">
                  of 100
                </span>
              </div>
            </div>

            <div className="md:hidden">
              <StatusBadge value={readiness.level} showDot />
              <p className="mt-1 text-xs text-slate-600">
                Requirement completeness
              </p>
            </div>
          </div>

          <div className="min-w-0 flex-1">
            <div className="hidden items-center gap-2.5 md:flex">
              <h2 className="text-base font-semibold text-slate-900">
                Requirement Completeness Score
              </h2>
              <StatusBadge value={readiness.level} showDot />
            </div>

            <p className="mt-1.5 text-sm leading-relaxed text-slate-700">
              {readiness.basis}
            </p>

            <div className="mt-3 flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
              <InfoIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
              <p>
                This score reflects how completely applicable requirement
                dimensions are specified in the client request. It is{" "}
                <strong className="font-medium text-slate-800">
                  not a guarantee of project success
                </strong>{" "}
                or estimate accuracy.
              </p>
            </div>

            {/* Resolved vs Unresolved decisions */}
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-slate-200 px-3 py-2">
                <p className="text-[11px] font-medium text-slate-500">
                  Resolved
                </p>
                <p className="mt-0.5 text-base font-bold text-emerald-700 tabular-nums">
                  {resolvedCount}
                  <span className="text-xs font-normal text-slate-500">
                    /{totalReqs}
                  </span>
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 px-3 py-2">
                <p className="text-[11px] font-medium text-slate-500">
                  Unclear
                </p>
                <p className="mt-0.5 text-base font-bold text-amber-700 tabular-nums">
                  {unclearCount}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 px-3 py-2">
                <p className="text-[11px] font-medium text-slate-500">
                  Missing
                </p>
                <p className="mt-0.5 text-base font-bold text-rose-700 tabular-nums">
                  {missingCount}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 px-3 py-2">
                <p className="text-[11px] font-medium text-slate-500">
                  Pending decisions
                </p>
                <p className="mt-0.5 text-base font-bold text-slate-900 tabular-nums">
                  {pendingDecisions.length}
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Dimension-level breakdown */}
      <section
        aria-label="Dimension-level breakdown"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900">
            Dimension Breakdown ({readiness.breakdown.length})
          </h2>
          <span className="text-xs text-slate-500">
            {confirmedDeliverables.length} confirmed deliverable
            {confirmedDeliverables.length === 1 ? "" : "s"} ·{" "}
            {pendingDecisions.length} unresolved decision
            {pendingDecisions.length === 1 ? "" : "s"}
          </span>
        </div>

        {readiness.breakdown.length === 0 ? (
          <div className="mt-4">
            <EmptyState
              title="No dimension breakdown available"
              description="ScopeLens did not return per-dimension scoring details for this analysis."
            />
          </div>
        ) : (
          <div className="mt-4 divide-y divide-slate-100">
            {readiness.breakdown.map((item) => {
              const dimScore = Math.max(0, Math.min(100, item.score));
              const reason = dimensionReasons[item.dimension];
              return (
                <div
                  key={item.dimension}
                  className="grid gap-2 py-3 sm:grid-cols-12 sm:items-center sm:gap-4"
                >
                  <div className="min-w-0 sm:col-span-4">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-sm font-medium text-slate-900">
                        {item.label}
                      </span>
                      {!item.applicable && (
                        <StatusBadge
                          value="neutral"
                          label="N/A"
                          size="xs"
                        />
                      )}
                    </div>
                    {reason && (
                      <p className="truncate text-xs text-slate-500" title={reason}>
                        {reason}
                      </p>
                    )}
                  </div>

                  <div className="sm:col-span-4">
                    <div
                      className="h-2 w-full overflow-hidden rounded-full bg-slate-100"
                      role="progressbar"
                      aria-valuenow={Math.round(dimScore)}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-label={`${item.label} completeness`}
                    >
                      <div
                        className={`h-full rounded-full transition-all ${getScoreBarClass(
                          dimScore
                        )}`}
                        style={{ width: `${dimScore}%` }}
                      />
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-2 text-xs sm:col-span-4 sm:justify-end">
                    <span className="inline-flex items-center gap-2 text-[11px] tabular-nums">
                      <span
                        className="text-emerald-700"
                        title="Confirmed count"
                      >
                        {item.confirmed_count}C
                      </span>
                      <span className="text-amber-700" title="Unclear count">
                        {item.unclear_count}U
                      </span>
                      <span className="text-rose-700" title="Missing count">
                        {item.missing_count}M
                      </span>
                    </span>
                    <span className="w-12 text-right font-semibold text-slate-900 tabular-nums">
                      {Math.round(dimScore)}%
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Critical Blockers */}
      <section aria-label="Critical blockers" className="space-y-3">
        <div className="flex items-center gap-2">
          <XCircleIcon className="h-4 w-4 text-rose-600" />
          <h2 className="text-sm font-semibold text-slate-900">
            Critical Blockers ({criticalBlockers.length})
          </h2>
        </div>

        {criticalBlockers.length === 0 ? (
          <EmptyState
            icon={CheckCircleIcon}
            title="No critical blockers flagged"
            description="No blocking gaps or conflicts were identified in this analysis."
          />
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {criticalBlockers.map((blocker) => (
              <article
                key={blocker.id}
                className="rounded-xl border border-rose-200 bg-white p-4 shadow-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-rose-800">
                      {blocker.id}
                    </span>
                    <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                      {formatCategoryLabel(blocker.category)}
                    </span>
                  </div>
                  {blocker.requirement_id && (
                    <button
                      type="button"
                      onClick={() => onJumpToRequirement(blocker.requirement_id)}
                      className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] font-medium text-indigo-700 hover:border-indigo-300 hover:bg-indigo-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                    >
                      {blocker.requirement_id}
                    </button>
                  )}
                </div>
                <p className="mt-2 text-sm font-medium text-slate-900">
                  {blocker.description}
                </p>
                <p className="mt-1.5 text-xs leading-relaxed text-rose-800">
                  <strong className="font-semibold">Impact:</strong>{" "}
                  {blocker.impact}
                </p>
              </article>
            ))}
          </div>
        )}
      </section>

      {/* Delivery Risks */}
      <section aria-label="Delivery risks" className="space-y-3">
        <div className="flex items-center gap-2">
          <AlertTriangleIcon className="h-4 w-4 text-amber-600" />
          <h2 className="text-sm font-semibold text-slate-900">
            Identified Risks ({risks.length})
          </h2>
        </div>

        {risks.length === 0 ? (
          <EmptyState
            icon={CheckCircleIcon}
            title="No delivery risks surfaced"
            description="No scope, budget, dependency, or timeline risks were reported."
          />
        ) : (
          <div className="space-y-3">
            {risks.map((risk) => (
              <article
                key={risk.id}
                className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-slate-600">
                      {risk.id}
                    </span>
                    <StatusBadge value={risk.severity} size="xs" showDot />
                    <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                      {formatCategoryLabel(risk.category)}
                    </span>
                  </div>
                  {risk.requirement_ids.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {risk.requirement_ids.map((reqId) => (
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
                <p className="mt-2 text-sm text-slate-900">{risk.description}</p>
                <p className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-xs leading-relaxed text-slate-700">
                  <strong className="font-semibold text-slate-900">
                    Suggested mitigation:
                  </strong>{" "}
                  {risk.mitigation}
                </p>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
