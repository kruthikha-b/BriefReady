import { useEffect, useRef, useState } from "react";
import { CheckIcon, CopyIcon } from "./Icons.jsx";

/**
 * Accessible copy-to-clipboard button (Owner: Durga).
 * Accepts an optional `onCopy` callback so Sulakshana's clipboard helper can be
 * plugged in without modifying this component.
 */
export default function CopyButton({
  text,
  label = "Copy",
  copiedLabel = "Copied",
  onCopy,
  variant = "secondary",
  size = "sm",
  ariaLabel,
  className = "",
}) {
  const [status, setStatus] = useState("idle"); // idle | copied | error
  const timerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  async function handleCopy() {
    try {
      if (onCopy) {
        await onCopy(text);
      } else if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        throw new Error("Clipboard API unavailable");
      }
      setStatus("copied");
    } catch {
      setStatus("error");
    }
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => setStatus("idle"), 2000);
  }

  const sizeClass =
    size === "xs"
      ? "px-2 py-1 text-xs gap-1"
      : "px-3 py-1.5 text-xs font-medium gap-1.5";

  const variantClass =
    status === "copied"
      ? "border-emerald-200 bg-emerald-50 text-emerald-800"
      : status === "error"
      ? "border-rose-200 bg-rose-50 text-rose-800"
      : variant === "primary"
      ? "border-indigo-600 bg-indigo-600 text-white hover:bg-indigo-700"
      : variant === "ghost"
      ? "border-transparent bg-transparent text-slate-600 hover:bg-slate-100 hover:text-slate-900"
      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 hover:text-slate-900";

  const displayText =
    status === "copied" ? copiedLabel : status === "error" ? "Copy failed" : label;

  return (
    <button
      type="button"
      onClick={handleCopy}
      aria-label={ariaLabel || `${label}`}
      className={`inline-flex shrink-0 items-center justify-center rounded-md border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-1 ${sizeClass} ${variantClass} ${className}`}
    >
      {status === "copied" ? (
        <CheckIcon className="h-3.5 w-3.5" />
      ) : (
        <CopyIcon className="h-3.5 w-3.5" />
      )}
      <span>{displayText}</span>
    </button>
  );
}
