import type { AgentExecutionPlan, ToolDefinition } from "@/lib/types";

export function AgentToolsPanel({
  tools,
  plan
}: {
  tools?: ToolDefinition[];
  plan?: AgentExecutionPlan;
}) {
  if (!tools?.length && !plan?.steps.length) {
    return null;
  }

  return (
    <section className="grid gap-5 lg:grid-cols-[1.35fr_1fr]">
      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-ink">MCP-ready Tools</h2>
            <p className="mt-1 text-sm text-steel">{tools?.length ?? 0} registered internal tools</p>
          </div>
          <span className="rounded-md bg-emerald-50 px-2 py-1 text-xs font-semibold text-emerald-700">Manifest only</span>
        </div>
        <div className="mt-4 overflow-hidden rounded-md border border-slate-100">
          <div className="grid grid-cols-[1.2fr_.8fr_.55fr_.5fr_.55fr] gap-2 bg-[#f8fbfc] px-3 py-2 text-xs font-semibold uppercase text-slate-500">
            <div>Tool</div>
            <div>Category</div>
            <div>Risk</div>
            <div>MCP</div>
            <div>Approval</div>
          </div>
          <div className="divide-y divide-slate-100">
            {(tools ?? []).map((tool) => (
              <div key={tool.name} className="grid grid-cols-[1.2fr_.8fr_.55fr_.5fr_.55fr] gap-2 px-3 py-3 text-sm">
                <div>
                  <div className="font-semibold text-ink">{tool.name}</div>
                  <div className="mt-1 line-clamp-2 text-xs text-steel">{tool.description}</div>
                </div>
                <div className="text-steel">{tool.category}</div>
                <div><span className={riskClass(tool.risk_level)}>{tool.risk_level}</span></div>
                <div className="text-steel">{tool.mcp_ready ? "ready" : "no"}</div>
                <div className="text-steel">{tool.requires_human_approval ? "yes" : "no"}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">Execution Plan</h2>
        <div className="mt-4 grid gap-3">
          {(plan?.steps ?? []).map((step) => (
            <div key={`${step.order}-${step.tool_name}`} className="grid grid-cols-[2rem_1fr] gap-3 rounded-md bg-[#f8fbfc] p-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-ink text-sm font-semibold text-white">{step.order}</div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-ink">{step.step_name}</span>
                  <span className={riskClass(step.risk_level)}>{step.risk_level}</span>
                </div>
                <div className="mt-1 text-sm font-medium text-steel">{step.tool_name}</div>
                <div className="mt-1 text-sm text-steel">{step.reason}</div>
                {step.requires_human_approval ? <div className="mt-1 text-xs font-semibold text-amberline">Human approval required</div> : null}
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function riskClass(risk: ToolDefinition["risk_level"]) {
  const base = "rounded-md px-2 py-1 text-xs font-semibold";
  if (risk === "high") {
    return `${base} bg-red-50 text-red-700`;
  }
  if (risk === "medium") {
    return `${base} bg-amber-50 text-amber-700`;
  }
  return `${base} bg-emerald-50 text-emerald-700`;
}
