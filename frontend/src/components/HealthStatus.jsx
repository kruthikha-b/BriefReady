import { useEffect, useState } from "react";
import { fetchHealth } from "../services/api.js";

/**
 * Quiet backend connectivity indicator.
 * Shows nothing in the normal header when healthy; surfaces a subtle warning
 * only when the backend cannot be reached.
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
    if (state.loading || !state.error) {
      return null;
    }
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800"
        title={`Backend unreachable: ${state.error}`}
      >
        <span className="h-1.5 w-1.5 rounded-full bg-amber-500" aria-hidden="true" />
        Backend offline
      </span>
    );
  }

  if (state.loading || !state.error) {
    return null;
  }

  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
      Backend unreachable: {state.error}. Live analysis requires the FastAPI
      server to be running.
    </div>
  );
}
