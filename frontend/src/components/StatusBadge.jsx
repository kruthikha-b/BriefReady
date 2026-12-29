/**
 * Accessible textual badges for requirement statuses, severities, priorities,
 * readiness levels, and edit provenance (Owner: Durga).
 *
 * Green, amber, and red are reserved strictly for meaningful statuses/risks.
 */

const VARIANT_STYLES = {
  // Requirement & brief statuses
  Confirmed: "bg-emerald-50 text-emerald-800 border-emerald-200",
  Partial: "bg-amber-50 text-amber-800 border-amber-200",
  Unclear: "bg-amber-50 text-amber-800 border-amber-200",
  Missing: "bg-rose-50 text-rose-800 border-rose-200",
  "To be confirmed": "bg-slate-100 text-slate-700 border-slate-300",

  // Severities & priorities
  Critical: "bg-rose-50 text-rose-800 border-rose-200",
  High: "bg-rose-50 text-rose-700 border-rose-200",
  Medium: "bg-amber-50 text-amber-800 border-amber-200",
  Low: "bg-slate-100 text-slate-700 border-slate-200",

  // Readiness levels
  "Not Ready": "bg-rose-50 text-rose-800 border-rose-200",
  "Needs Clarification": "bg-amber-50 text-amber-800 border-amber-200",
  "Mostly Ready": "bg-indigo-50 text-indigo-800 border-indigo-200",
  Ready: "bg-emerald-50 text-emerald-800 border-emerald-200",

  // Question / contradiction statuses
  Open: "bg-amber-50 text-amber-800 border-amber-200",
  "Needs Client Review": "bg-rose-50 text-rose-800 border-rose-200",
  Answered: "bg-emerald-50 text-emerald-800 border-emerald-200",
  Resolved: "bg-emerald-50 text-emerald-800 border-emerald-200",
  Deferred: "bg-slate-100 text-slate-700 border-slate-200",

  // Provenance & mode tags
  ai_extracted: "bg-slate-100 text-slate-700 border-slate-200",
  manual_edit: "bg-indigo-50 text-indigo-800 border-indigo-200",
  demo: "bg-amber-50 text-amber-900 border-amber-300",
  live: "bg-emerald-50 text-emerald-800 border-emerald-200",
  neutral: "bg-slate-100 text-slate-700 border-slate-200",
  indigo: "bg-indigo-50 text-indigo-700 border-indigo-200",
};

const LABEL_MAP = {
  ai_extracted: "Source-extracted",
  manual_edit: "Manual edit",
};

const DOT_STYLES = {
  Confirmed: "bg-emerald-600",
  Ready: "bg-emerald-600",
  Answered: "bg-emerald-600",
  Resolved: "bg-emerald-600",
  live: "bg-emerald-600",
  Partial: "bg-amber-500",
  Unclear: "bg-amber-500",
  Medium: "bg-amber-500",
  "Needs Clarification": "bg-amber-500",
  Open: "bg-amber-500",
  demo: "bg-amber-500",
  Missing: "bg-rose-600",
  Critical: "bg-rose-600",
  High: "bg-rose-600",
  "Not Ready": "bg-rose-600",
  "Needs Client Review": "bg-rose-600",
  manual_edit: "bg-indigo-600",
  "Mostly Ready": "bg-indigo-600",
  indigo: "bg-indigo-600",
};

export function formatCategoryLabel(category) {
  if (!category) return "General";
  return category
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export default function StatusBadge({
  value,
  label,
  size = "sm",
  showDot = false,
  className = "",
}) {
  const style = VARIANT_STYLES[value] || VARIANT_STYLES.neutral;
  const displayLabel = label ?? LABEL_MAP[value] ?? value;
  const sizeClass =
    size === "xs"
      ? "px-2 py-0.5 text-[11px] leading-4"
      : "px-2.5 py-0.5 text-xs leading-4";
  const dotColor = DOT_STYLES[value] || "bg-slate-400";

  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border font-medium ${sizeClass} ${style} ${className}`}
    >
      {showDot && (
        <span
          className={`h-1.5 w-1.5 shrink-0 rounded-full ${dotColor}`}
          aria-hidden="true"
        />
      )}
      <span>{displayLabel}</span>
    </span>
  );
}
