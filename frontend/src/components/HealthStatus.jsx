import { useEffect, useState } from "react";
import { fetchHealth } from "../services/api.js";

/**
 * Compact backend connectivity pill (Owner: Durga).
 * Calls Sulakshana's fetchHealth() helper from services/api.js.
 */
export default function HealthStatus({ compact = false }) {
  const [state, setState] = useState({ loading: true, data: null, error: null });

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((data) => {
        if (active) setState({ loading: false, data, error: null });
      })
      .catch((error) => {
        if (active) {
          setState({ loading: false, data: null, error: error.message });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  if (compact) {
    if (state.loading) {
      return (
        <span
          className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-600"
          title="Checking backend connectivity"
        >
          <span className="h-1.5 w-1.5 rounded-full bg-slate-400" aria-hidden="true" />
          Checking API
        </span>
      );
    }
    if (state.error) {
      return (
        <span
          className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800"
          title={`Backend unreachable: ${state.error}`}
        >
          <span className="h-1.5 w-1.5 rounded-full bg-amber-500" aria-hidden="true" />
          API offline
        </span>
      );
    }
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800"
        title={`${state.data.service} v${state.data.version} (${state.data.environment})`}
      >
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-600" aria-hidden="true" />
        API connected
      </span>
    );
  }

  if (state.loading) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
        Checking backend health…
      </div>
    );
  }

  if (state.error) {
    return (
      <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
        Backend unreachable: {state.error}. Live analysis requires the FastAPI
        server; mock demonstration mode remains available for review.
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
      API healthy: <strong>{state.data.service}</strong> v{state.data.version} (
      {state.data.environment})
    </div>
  );
}
