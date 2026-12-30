import {
  AlertTriangleIcon,
  InfoIcon,
  SpinnerIcon,
  XCircleIcon,
} from "./Icons.jsx";

/**
 * Reusable empty, info, warning, error, and loading banners (Owner: Durga).
 */
const TONE_MAP = {
  info: {
    container: "border-slate-200 bg-slate-50 text-slate-700",
    icon: "text-indigo-600",
    Icon: InfoIcon,
  },
  warning: {
    container: "border-amber-200 bg-amber-50 text-amber-900",
    icon: "text-amber-600",
    Icon: AlertTriangleIcon,
  },
  error: {
    container: "border-rose-200 bg-rose-50 text-rose-900",
    icon: "text-rose-600",
    Icon: XCircleIcon,
  },
  loading: {
    container: "border-indigo-200 bg-indigo-50 text-indigo-900",
    icon: "text-indigo-600",
    Icon: SpinnerIcon,
  },
};

export function StateBanner({
  tone = "info",
  title,
  message,
  action,
  role,
  className = "",
}) {
  const { container, icon, Icon } = TONE_MAP[tone] || TONE_MAP.info;
  const ariaRole = role || (tone === "error" ? "alert" : "status");

  return (
    <div
      role={ariaRole}
      className={`flex items-start gap-3 rounded-lg border px-4 py-3 text-sm ${container} ${className}`}
    >
      <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${icon}`} />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold">{title}</p>}
        {message && (
          <p className={`${title ? "mt-0.5" : ""} leading-relaxed opacity-95`}>
            {message}
          </p>
        )}
        {action && <div className="mt-3 flex flex-wrap gap-2">{action}</div>}
      </div>
    </div>
  );
}

export function EmptyState({ icon: Icon = InfoIcon, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white px-6 py-10 text-center">
      <div className="flex h-10 w-10 items-center justify-center rounded-full bg-slate-100 text-slate-500">
        <Icon className="h-5 w-5" />
      </div>
      <h3 className="mt-3 text-sm font-semibold text-slate-900">{title}</h3>
      {description && (
        <p className="mt-1 max-w-md text-sm text-slate-600">{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export default StateBanner;
