import type { MigrationPlan } from "@/lib/types";

export function MigrationPlanView({ plan }: { plan?: MigrationPlan }) {
  if (!plan) {
    return <section className="rounded-md border border-dashed border-slate-300 bg-white p-5 text-sm text-steel">Migration plan appears after generation.</section>;
  }

  return (
    <section className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-ink">Migration plan</h2>
        <span className="rounded-md bg-teal-50 px-3 py-1 text-sm font-medium text-signal">{Math.round(plan.confidence_score * 100)}% confidence</span>
      </div>
      <p className="mt-3 text-sm text-steel">{plan.recommended_strategy}</p>
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <List title="Rationale" items={plan.rationale} />
        <List title="Human intervention" items={plan.human_intervention_items} />
        <List title="Unsupported or risky" items={plan.unsupported_features} />
        <List title="KMP reusable modules" items={plan.kmp_plan.reusable_modules} />
      </div>
    </section>
  );
}

function List({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <h3 className="text-sm font-semibold text-ink">{title}</h3>
      <ul className="mt-2 space-y-1 text-sm text-steel">
        {(items.length ? items : ["None"]).map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

