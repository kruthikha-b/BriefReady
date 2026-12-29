/**
 * Frontend API client stub (Owner: Sulakshana).
 * Never store secrets or API keys in Vite env variables.
 */

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"
).replace(/\/+$/, "");

export async function fetchHealth() {
  const response = await fetch(`${API_BASE_URL}/api/health`);
  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }
  return response.json();
}

export async function analyzeRequest(_requestText) {
  throw new Error(
    "POST /api/analyze is not yet implemented. Use docs/mock-response.json during parallel frontend development."
  );
}
