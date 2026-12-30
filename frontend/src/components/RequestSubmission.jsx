import { useId } from "react";
import brLogo from "../assets/br-logo.png";
import { ArrowRightIcon, FileTextIcon, LockIcon, SpinnerIcon } from "./Icons.jsx";
import { StateBanner } from "./StateBanner.jsx";

const MAX_DISPLAY_CHARS = 20000;

/**
 * Clean, welcoming request submission landing page matching the BR brand identity.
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
    <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6 sm:py-14">
      <div className="flex flex-col items-center text-center">
        <img
          src={brLogo}
          alt="BriefReady briefcase monogram"
          className="h-14 w-auto object-contain sm:h-16"
        />
        <p className="mt-3 text-xs font-semibold uppercase tracking-[0.18em] text-[#5448B8]">
          Verify. Clarify. Build with Confidence.
        </p>
        <h1 className="mt-2.5 text-3xl font-semibold tracking-tight text-[#101830] sm:text-4xl">
          Turn client requests into clear project briefs.
        </h1>
        <p className="mt-2.5 max-w-xl text-sm leading-relaxed text-slate-600 sm:text-base">
          Paste a client message to separate confirmed scope from unclear
          assumptions and missing decisions—linked directly to the original
          wording.
        </p>
      </div>

      {isMockMode && (
        <div className="mt-6">
          <StateBanner
            tone="warning"
            title="Sample mode is active"
            message="Analysing loads the built-in ceramics storefront sample instead of calling the live AI service."
          />
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        noValidate
        className="mt-7 rounded-xl border border-slate-200 bg-white p-5 sm:p-7"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <label
            htmlFor={textareaId}
            className="text-sm font-medium text-[#101830]"
          >
            Client request
          </label>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onLoadSample}
              disabled={isLoading}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:border-[#5448B8]/50 hover:text-[#5448B8] disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
            >
              <FileTextIcon className="h-3.5 w-3.5" />
              <span>Load sample request</span>
            </button>
            {requestText.length > 0 && (
              <button
                type="button"
                onClick={onClear}
                disabled={isLoading}
                className="rounded-md px-2 py-1 text-xs font-medium text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8]"
              >
                Clear
              </button>
            )}
          </div>
        </div>

        <textarea
          id={textareaId}
          name="request_text"
          rows={10}
          value={requestText}
          onChange={(e) => onRequestTextChange(e.target.value)}
          disabled={isLoading}
          placeholder="Paste the client's email, chat message, or project notes here..."
          aria-invalid={Boolean(validationError || isOverLimit)}
          aria-describedby="request-help request-validation"
          className={`mt-2 w-full resize-y rounded-lg border bg-slate-50/50 px-3.5 py-3 text-sm leading-relaxed text-[#101830] placeholder:text-slate-400 transition-colors focus:bg-white focus:outline-none focus:ring-2 ${
            validationError || isOverLimit
              ? "border-rose-300 focus:border-rose-500 focus:ring-rose-100"
              : "border-slate-300 focus:border-[#5448B8] focus:ring-[#5448B8]/15"
          } disabled:cursor-not-allowed disabled:opacity-70`}
        />

        <div
          id="request-help"
          className="mt-1.5 flex items-center justify-between gap-2 text-xs text-slate-500"
        >
          <span>Original wording stays unchanged during review.</span>
          <span
            className={`tabular-nums ${
              isOverLimit ? "font-semibold text-rose-700" : ""
            }`}
          >
            {charCount.toLocaleString()} / {MAX_DISPLAY_CHARS.toLocaleString()}
          </span>
        </div>

        {isMockMode && requestText.trim().length > 0 && !sampleMatchesCurrent && (
          <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
            Sample mode displays the built-in ceramics storefront brief instead
            of analysing custom text.
          </div>
        )}

        <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div className="min-w-0 flex-1 sm:max-w-sm">
            <label
              htmlFor={labelId}
              className="block text-xs font-medium text-slate-700"
            >
              Project name{" "}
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
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-[#101830] placeholder:text-slate-400 focus:border-[#5448B8] focus:outline-none focus:ring-2 focus:ring-[#5448B8]/15 disabled:cursor-not-allowed disabled:opacity-70"
            />
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[#101830] px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-[#5448B8] disabled:cursor-not-allowed disabled:bg-slate-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5448B8] focus-visible:ring-offset-2 sm:w-auto"
          >
            {isLoading ? (
              <>
                <SpinnerIcon className="h-4 w-4" />
                <span>Analysing…</span>
              </>
            ) : (
              <>
                <span>Analyse Request</span>
                <ArrowRightIcon className="h-4 w-4" />
              </>
            )}
          </button>
        </div>

        <div id="request-validation" className="mt-4 space-y-3">
          {validationError && (
            <StateBanner tone="error" message={validationError} />
          )}

          {apiError && (
            <StateBanner
              tone="error"
              title="Analysis could not be completed"
              message={apiError}
              action={
                <button
                  type="button"
                  onClick={onInspectDemoFixture}
                  className="inline-flex items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 transition-colors hover:bg-rose-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
                >
                  <FileTextIcon className="h-3.5 w-3.5" />
                  <span>Open sample brief instead</span>
                </button>
              }
            />
          )}
        </div>

        <div className="mt-5 flex items-start gap-2 border-t border-slate-100 pt-4 text-xs leading-relaxed text-slate-500">
          <LockIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
          <p>
            Requests are processed by an AI service strictly as data to draft
            your brief. Avoid pasting passwords, API keys, or sensitive personal
            information.
          </p>
        </div>
      </form>
    </main>
  );
}
