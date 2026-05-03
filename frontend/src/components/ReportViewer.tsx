export function ReportViewer({ reports }: { reports?: Record<string, unknown> }) {
  if (!reports) {
    return <section className="rounded-md border border-dashed border-slate-300 bg-white p-5 text-sm text-steel">Reports appear after generation.</section>;
  }

  return (
    <section className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold text-ink">Reports</h2>
      <div className="mt-4 grid gap-3">
        {Object.entries(reports).map(([name, value]) => (
          <details key={name} className="rounded-md border border-slate-200 p-3">
            <summary className="cursor-pointer text-sm font-semibold text-ink">{name}</summary>
            <pre className="mt-3 max-h-96 overflow-auto rounded-md bg-slate-950 p-3 text-xs text-slate-100">
              {typeof value === "string" ? value : JSON.stringify(value, null, 2)}
            </pre>
          </details>
        ))}
      </div>
    </section>
  );
}

