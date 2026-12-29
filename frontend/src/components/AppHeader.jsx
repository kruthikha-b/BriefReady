import HealthStatus from "./HealthStatus.jsx";
import StatusBadge from "./StatusBadge.jsx";
import { ArrowLeftIcon, LogoMark } from "./Icons.jsx";

/**
 * Top application bar shared across submission and workspace views (Owner: Durga).
 */
export default function AppHeader({
  view,
  dataSource,
  isMockMode,
  onNewRequest,
}) {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-sm">
      <div className="mx-auto flex h-16 max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={view === "workspace" ? onNewRequest : undefined}
            className={`flex items-center gap-2.5 rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
              view === "workspace" ? "cursor-pointer" : "cursor-default"
            }`}
            aria-label="BriefReady home"
          >
            <LogoMark className="h-8 w-8 shrink-0" />
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-base font-semibold tracking-tight text-slate-900">
                  BriefReady
                </span>
                <span className="hidden rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-slate-500 sm:inline-block">
                  Scope Review
                </span>
              </div>
              <p className="hidden truncate text-xs text-slate-500 md:block">
                Verify. Clarify. Build with Confidence.
              </p>
            </div>
          </button>
        </div>

        <div className="flex shrink-0 items-center gap-2 sm:gap-3">
          {view === "workspace" && dataSource === "mock" && (
            <StatusBadge value="demo" label="Demo fixture" showDot size="xs" />
          )}
          {view === "workspace" && dataSource === "live" && (
            <StatusBadge value="live" label="Live analysis" showDot size="xs" />
          )}
          {view === "submission" && isMockMode && (
            <StatusBadge
              value="demo"
              label="Mock mode enabled"
              showDot
              size="xs"
            />
          )}

          <div className="hidden sm:block">
            <HealthStatus compact />
          </div>

          {view === "workspace" && (
            <button
              type="button"
              onClick={onNewRequest}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
            >
              <ArrowLeftIcon className="h-3.5 w-3.5" />
              <span>New Request</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
