import type { AppIR } from "@/lib/types";

export function AnalysisSummary({ appIR }: { appIR?: AppIR }) {
  if (!appIR) {
    return <Empty title="Analysis summary" />;
  }

  return (
    <section className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold text-ink">Analysis summary</h2>
      <div className="mt-4 grid gap-3 md:grid-cols-3">
        <Metric label="Source" value={appIR.detected_source_type} />
        <Metric label="Real screens" value={String(appIR.screens.filter((screen) => (screen.role ?? "screen") === "screen").length)} />
        <Metric label="APIs" value={String(appIR.api_endpoints.length)} />
      </div>
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <List title="Frameworks" items={appIR.source_frameworks} />
        <List title="Translation" items={[appIR.source_grounded_translation ? "Source-grounded Kotlin/Compose translation enabled" : "Source-grounding not recorded"]} />
        <List title="Ignored helpers" items={appIR.screens.filter((screen) => (screen.role ?? "screen") !== "screen").map((screen) => `${screen.name} (${screen.role})`)} />
        <List title="Compose UI tree" items={(appIR.compose_ui_tree ?? []).slice(0, 8).map((tree) => `${tree.function_name}: ${tree.root.children.map((node) => node.type).join(", ") || "no UI nodes"}`)} />
        <List title="ViewModels" items={appIR.view_models ?? []} />
        <List title="Repositories" items={appIR.repositories ?? []} />
        <List title="Business logic" items={appIR.business_logic_items ?? []} />
        <List title="APIs" items={appIR.api_endpoints.map((endpoint) => `${endpoint.method} ${endpoint.path}`)} />
        <List title="Platform risks" items={appIR.platform_risks ?? []} />
        <List title="Risk items" items={appIR.risk_items} />
      </div>
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md bg-mist p-3">
      <div className="text-xs uppercase tracking-wide text-steel">{label}</div>
      <div className="mt-1 text-xl font-semibold text-ink">{value}</div>
    </div>
  );
}

function List({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <h3 className="text-sm font-semibold text-ink">{title}</h3>
      <ul className="mt-2 space-y-1 text-sm text-steel">
        {(items.length ? items : ["None detected"]).map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

function Empty({ title }: { title: string }) {
  return <section className="rounded-md border border-dashed border-slate-300 bg-white p-5 text-sm text-steel">{title} appears after generation.</section>;
}
