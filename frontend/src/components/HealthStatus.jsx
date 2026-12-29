import { useEffect, useState } from "react";
import { fetchHealth } from "../services/api.js";

/**
 * Minimal backend connectivity indicator (Owner: Durga / Sulakshana).
 */
export default function HealthStatus() {
  const [state, setState] = useState({ loading: true, data: null, error: null });

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((data) => {
        if (active) setState({ loading: false, data, error: null });
      })
      .catch((error) => {
        if (active) setState({ loading: false, data: null, error: error.message });
      });
    return () => {
      active = false;
    };
  }, []);

  if (state.loading) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600">
        Checking backend health…
      </div>
    );
  }

  if (state.error) {
    return (
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
        Backend unreachable: {state.error}. Start the FastAPI server or use{" "}
        <code>docs/mock-response.json</code> for mock development.
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
      API healthy: <strong>{state.data.service}</strong> v{state.data.version} (
      {state.data.environment})
    </div>
  );
}
