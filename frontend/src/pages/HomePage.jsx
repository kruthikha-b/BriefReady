import HealthStatus from "../components/HealthStatus.jsx";

/**
 * Foundation landing shell (Owner: Durga).
 * Replace with the final BriefReady workspace UI during feature development.
 */
export default function HomePage() {
  return (
    <main className="mx-auto max-w-2xl px-6 py-16">
      <h1 className="text-3xl font-bold tracking-tight text-slate-900">
        BriefReady
      </h1>
      <p className="mt-2 text-slate-600">
        Project foundation is running. Convert a pasted client request into an
        evidence-backed, editable project brief.
      </p>

      <div className="mt-8">
        <HealthStatus />
      </div>

      <section className="mt-8 rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
          Next Integration Points
        </h2>
        <ul className="mt-3 space-y-1 text-sm text-slate-700">
          <li>
            API Contract: <code>docs/api-contract.md</code>
          </li>
          <li>
            Mock Response: <code>docs/mock-response.json</code>
          </li>
          <li>
            Shared Schemas: <code>backend/app/schemas.py</code>
          </li>
        </ul>
      </section>
    </main>
  );
}
