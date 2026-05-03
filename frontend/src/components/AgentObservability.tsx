import type { AgentStepEvent, TraceResponse } from "@/lib/types";

export function AgentObservability({ traceResponse }: { traceResponse?: TraceResponse }) {
  if (!traceResponse) {
    return null;
  }

  const { trace, metrics, ai_metadata } = traceResponse;
  const fallbackChain = ai_metadata.ai_fallback_chain ?? [];

  return (
    <section className="grid gap-5">
      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-ink">Agent Trace Timeline</h2>
            <p className="mt-1 text-sm text-steel">{trace.events.length} steps · {metrics.total_runtime_ms} ms runtime</p>
          </div>
          <div className="text-sm font-medium text-ink">{ai_metadata.ai_provider_used ?? "deterministic"} · {ai_metadata.ai_model_used ?? "deterministic"}</div>
        </div>
        <div className="mt-5 grid gap-3">
          {trace.events.map((event, index) => (
            <TraceRow key={`${event.step_name}-${index}`} event={event} index={index} />
          ))}
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <h2 className="text-lg font-semibold text-ink">Optimization Metrics</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <Metric label="Files scanned" value={metrics.files_scanned} />
            <Metric label="Screens" value={metrics.screens_detected} />
            <Metric label="Models" value={metrics.models_detected} />
            <Metric label="Endpoints" value={metrics.endpoints_detected} />
            <Metric label="Dependencies" value={metrics.dependencies_detected} />
            <Metric label="Generated files" value={metrics.generated_files_count} />
            <Metric label="KMP candidates" value={metrics.kmp_candidates_count} />
            <Metric label="Unsupported" value={metrics.unsupported_features_count} />
            <Metric label="Manual items" value={metrics.human_intervention_count} />
          </div>
        </div>

        <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">Fallback Chain</h2>
          <div className="mt-4 grid gap-2 text-sm text-steel">
            {fallbackChain.length ? fallbackChain.map((item, index) => <div key={`${item}-${index}`}>{item}</div>) : <div>No fallback used</div>}
            {ai_metadata.ai_error_summary ? <div className="mt-2 text-amberline">{ai_metadata.ai_error_summary}</div> : null}
          </div>
        </div>
      </div>

      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">Coverage Scores</h2>
        <div className="mt-4 grid gap-4">
          <Score label="Screen coverage" value={metrics.screen_coverage_score} />
          <Score label="Model coverage" value={metrics.model_coverage_score} />
          <Score label="API coverage" value={metrics.api_coverage_score} />
          <Score label="Parity score" value={metrics.parity_score} />
        </div>
      </div>
    </section>
  );
}

function TraceRow({ event, index }: { event: AgentStepEvent; index: number }) {
  return (
    <div className="grid gap-3 rounded-md border border-slate-100 bg-[#f8fbfc] p-3 sm:grid-cols-[2rem_1fr_auto] sm:items-center">
      <div className="flex h-8 w-8 items-center justify-center rounded-full bg-ink text-sm font-semibold text-white">{index + 1}</div>
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold text-ink">{event.agent_name}</span>
          <span className={statusClass(event.status)}>{event.status}</span>
        </div>
        <div className="mt-1 text-sm text-steel">{event.step_name}</div>
        {event.output_summary ? <div className="mt-1 text-sm text-steel">{event.output_summary}</div> : null}
        {event.error_summary ? <div className="mt-1 text-sm text-red-700">{event.error_summary}</div> : null}
      </div>
      <div className="text-sm font-medium text-ink">{event.duration_ms ?? 0} ms</div>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-md bg-[#f8fbfc] p-3">
      <div className="text-xs font-semibold uppercase text-slate-500">{label}</div>
      <div className="mt-2 text-2xl font-semibold text-ink">{value}</div>
    </div>
  );
}

function Score({ label, value }: { label: string; value: number }) {
  const pct = Math.max(0, Math.min(100, Math.round(value * 100)));
  return (
    <div>
      <div className="mb-2 flex items-center justify-between text-sm">
        <span className="font-medium text-ink">{label}</span>
        <span className="text-steel">{pct}%</span>
      </div>
      <div className="h-2 rounded-full bg-slate-100">
        <div className="h-2 rounded-full bg-signal" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function statusClass(status: AgentStepEvent["status"]) {
  const base = "rounded-md px-2 py-1 text-xs font-semibold";
  if (status === "success") {
    return `${base} bg-emerald-50 text-emerald-700`;
  }
  if (status === "fallback") {
    return `${base} bg-amber-50 text-amber-700`;
  }
  if (status === "failed") {
    return `${base} bg-red-50 text-red-700`;
  }
  if (status === "running") {
    return `${base} bg-blue-50 text-blue-700`;
  }
  return `${base} bg-slate-100 text-slate-600`;
}
