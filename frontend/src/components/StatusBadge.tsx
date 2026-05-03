export type BadgeTone = "passed" | "warning" | "failed" | "skipped" | "structural" | "ai" | "fallback" | "neutral";

export function StatusBadge({ label, tone }: { label: string; tone?: BadgeTone }) {
  const selectedTone = tone ?? toneFromLabel(label);
  return <span className={`inline-flex w-fit items-center rounded-md px-2 py-1 text-xs font-semibold ${toneClass(selectedTone)}`}>{label}</span>;
}

export function toneFromLabel(label: string): BadgeTone {
  const value = label.toLowerCase().replace(/_/g, " ");
  if (value.includes("passed") || value.includes("success")) return "passed";
  if (value.includes("failed") || value.includes("error")) return "failed";
  if (value.includes("warning") || value.includes("partial") || value.includes("fallback")) return "warning";
  if (value.includes("skipped")) return "skipped";
  if (value.includes("structural")) return "structural";
  if (value.includes("ai enhanced") || value.includes("gemini") || value.includes("openrouter") || value.includes("openai")) return "ai";
  if (value.includes("deterministic")) return "fallback";
  return "neutral";
}

function toneClass(tone: BadgeTone) {
  if (tone === "passed") return "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-100";
  if (tone === "warning") return "bg-amber-50 text-amber-700 ring-1 ring-amber-100";
  if (tone === "failed") return "bg-red-50 text-red-700 ring-1 ring-red-100";
  if (tone === "skipped") return "bg-slate-100 text-slate-600 ring-1 ring-slate-200";
  if (tone === "structural") return "bg-cyan-50 text-cyan-700 ring-1 ring-cyan-100";
  if (tone === "ai") return "bg-violet-50 text-violet-700 ring-1 ring-violet-100";
  if (tone === "fallback") return "bg-blue-50 text-blue-700 ring-1 ring-blue-100";
  return "bg-mist text-steel ring-1 ring-slate-200";
}
