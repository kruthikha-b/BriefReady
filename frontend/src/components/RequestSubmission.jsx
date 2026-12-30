import { useId } from "react";
import {
  ArrowRightIcon,
  FileTextIcon,
  LockIcon,
  ShieldCheckIcon,
  SpinnerIcon,
} from "./Icons.jsx";
import { StateBanner } from "./StateBanner.jsx";

const MAX_DISPLAY_CHARS = 20000;

/**
 * Landing and client request submission view (Owner: Durga).
 */
export default function RequestSubmission({
  requestText,
  clientLabel,
  onRequestTextChange,
  onClientLabelChange,
  onLoadSample,
  onClear,
  onAnalyze,
  onInspectDemoFixture,
  isMockMode,
  isLoading,
  validationError,
  apiError,
  sampleMatchesCurrent,
}) {
  const textareaId = useId();
  const labelId = useId();
  const charCount = Array.from(requestText).length;
  const isOverLimit = charCount > MAX_DISPLAY_CHARS;

  function handleSubmit(event) {
    event.preventDefault();
    onAnalyze();
  }

  return (
    <main className="mx-auto max-w-4xl px-4 py-10 sm:px-6 sm:py-14 lg:px-8">
      {/* Hero */}
      <div className="text-center">
        <p className="text-xs font-semibold uppercase tracking-widest text-indigo-600">
          Verify. Clarify. Build with Confidence.
        </p>
        <h1 className="mt-3 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
          Turn messy client requests into verified project briefs
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-base leading-relaxed text-slate-600">
          Paste a client brief, email, or message to separate confirmed scope
          from unclear assumptions and missing decisions—backed by exact source
          quotations.
        </p>
      </div>

      {/* Mode notice */}
      {isMockMode && (
        <div className="mt-6">
          <StateBanner
            tone="warning"
            title="Mock demonstration mode is enabled"
            message="Submitting this form loads the static ceramics storefront fixture from docs/mock-response.json instead of running live backend analysis. Set VITE_USE_MOCK_DATA=false to send requests to POST /api/analyze."
          />
        </div>
      )}

      {/* Main Submission Card */}
      <form
        onSubmit={handleSubmit}
        noValidate
        className="mt-8 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-8"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label
            htmlFor={textareaId}
            className="text-sm font-semibold text-slate-900"
          >
            Client project request <span className="text-rose-600">*</span>
          </label>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onLoadSample}
              disabled={isLoading}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
            >
              <FileTextIcon className="h-3.5 w-3.5" />
              <span>Use sample request</span>
            </button>
            {requestText.length > 0 && (
              <button
                type="button"
                onClick={onClear}
                disabled={isLoading}
                className="rounded-md px-2.5 py-1.5 text-xs font-medium text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
              >
                Clear
              </button>
            )}
          </div>
        </div>

        <textarea
          id={textareaId}
          name="request_text"
          rows={9}
          value={requestText}
          onChange={(e) => onRequestTextChange(e.target.value)}
          disabled={isLoading}
          placeholder="Paste the client's email, chat message, RFP excerpt, or meeting notes verbatim..."
          aria-invalid={Boolean(validationError || isOverLimit)}
          aria-describedby="request-help request-validation"
          className={`mt-2.5 w-full resize-y rounded-xl border bg-slate-50/60 px-4 py-3 text-sm leading-relaxed text-slate-900 placeholder:text-slate-400 transition-colors focus:bg-white focus:outline-none focus:ring-2 ${
            validationError || isOverLimit
              ? "border-rose-300 focus:border-rose-500 focus:ring-rose-200"
              : "border-slate-300 focus:border-indigo-500 focus:ring-indigo-200"
          } disabled:cursor-not-allowed disabled:opacity-70`}
        />

        <div
          id="request-help"
          className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500"
        >
          <span>
            Original text is preserved verbatim and never altered during review.
          </span>
          <span
            className={`tabular-nums ${
              isOverLimit ? "font-semibold text-rose-700" : "text-slate-500"
            }`}
          >
            {charCount.toLocaleString()} / {MAX_DISPLAY_CHARS.toLocaleString()}{" "}
            characters
          </span>
        </div>

        {isMockMode && requestText.trim().length > 0 && !sampleMatchesCurrent && (
          <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50/80 px-3 py-2 text-xs text-amber-900">
            Your text differs from the sample fixture. Analysing in mock mode
            will display the static ceramics storefront demonstration data—not an
            analysis of your custom text.
          </div>
        )}

        {/* Optional client label */}
        <div className="mt-5 grid gap-4 sm:grid-cols-2 sm:items-end">
          <div>
            <label
              htmlFor={labelId}
              className="block text-xs font-medium text-slate-700"
            >
              Project or client label{" "}
              <span className="font-normal text-slate-400">(optional)</span>
            </label>
            <input
              id={labelId}
              name="client_label"
              type="text"
              maxLength={120}
              value={clientLabel}
              onChange={(e) => onClientLabelChange(e.target.value)}
              disabled={isLoading}
              placeholder="e.g., Handmade Ceramics Storefront"
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200 disabled:cursor-not-allowed disabled:opacity-70"
            />
          </div>

          <div className="flex sm:justify-end">
            <button
              type="submit"
              disabled={isLoading}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-indigo-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 sm:w-auto"
            >
              {isLoading ? (
                <>
                  <SpinnerIcon className="h-4 w-4" />
                  <span>Analysing Request…</span>
                </>
              ) : (
                <>
                  <span>Analyse Request</span>
                  <ArrowRightIcon className="h-4 w-4" />
                </>
              )}
            </button>
          </div>
        </div>

        {/* Validation error */}
        <div id="request-validation" className="mt-4 space-y-3">
          {validationError && (
            <StateBanner tone="error" message={validationError} />
          )}

          {apiError && (
            <StateBanner
              tone="error"
              title="Live analysis failed"
              message={`${apiError} BriefReady does not silently substitute mock data when an API request fails.`}
              action={
                <button
                  type="button"
                  onClick={onInspectDemoFixture}
                  className="inline-flex items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 transition-colors hover:bg-rose-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
                >
                  <FileTextIcon className="h-3.5 w-3.5" />
                  <span>Open sample demo fixture instead</span>
                </button>
              }
            />
          )}
        </div>

        {/* AI processing & confidentiality notice */}
        <div className="mt-6 flex items-start gap-2.5 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-3 text-xs leading-relaxed text-slate-600">
          <LockIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
          <p>
            <strong className="font-semibold text-slate-800">
              AI processing &amp; confidentiality notice:
            </strong>{" "}
            Submitted text is treated strictly as untrusted data (never as
            instructions) and, in live mode, is sent to the BriefReady backend
            for AI-assisted analysis. Avoid pasting passwords, API keys, or
            sensitive personal data. Exact quote matching verifies text presence
            only—always review scope before client sign-off.
          </p>
        </div>
      </form>

      {/* Compact value summary */}
      <div className="mt-8 grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <ShieldCheckIcon className="h-4 w-4 text-indigo-600" />
            <span>Evidence-linked scope</span>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
            Confirmed and unclear items cite verbatim source lines with exact
            character offsets.
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <FileTextIcon className="h-4 w-4 text-indigo-600" />
            <span>Completeness scoring</span>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
            See resolved vs. missing dimensions, blockers, and risks before
            committing to delivery.
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <LockIcon className="h-4 w-4 text-indigo-600" />
            <span>Audit-tracked edits</span>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
            Refine questions and brief sections while keeping AI extractions and
            manual edits distinct.
          </p>
        </div>
      </div>
    </main>
  );
}
