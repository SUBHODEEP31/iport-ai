import Link from "next/link";
import { ArrowRight, Boxes, BrainCircuit, GitBranch, ShieldCheck, Sparkles } from "lucide-react";

export default function HomePage() {
  return (
    <main className="min-h-screen bg-[#f7fafb]">
      <section className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-col gap-8 px-6 py-12 md:flex-row md:items-center md:justify-between">
          <div className="max-w-3xl">
            <p className="text-sm font-semibold uppercase text-signal">PortPilot AI</p>
            <h1 className="mt-3 text-4xl font-semibold text-ink md:text-5xl">Agentic AI for mobile app migration</h1>
            <p className="mt-4 max-w-2xl text-base leading-7 text-steel">
              Migrate Android, iOS, and Flutter projects toward native SwiftUI, Kotlin/Compose, and KMP shared logic.
              PortPilot analyzes the repo, builds AppIR, recommends migration strategy, generates scaffolds, verifies output,
              and shows the agent trace behind the decision.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <Badge>Android/iOS/Flutter input</Badge>
              <Badge>Native/KMP output</Badge>
              <Badge>Gemini/OpenRouter ready</Badge>
            </div>
          </div>
          <Link
            href="/new-migration"
            className="inline-flex w-fit items-center gap-2 rounded-md bg-signal px-4 py-2 text-sm font-semibold text-white"
          >
            <ArrowRight size={16} />
            Start demo
          </Link>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-6 py-8">
        <div className="grid gap-3 md:grid-cols-4">
          <Step number="1" title="Upload repo" text="Use a local path, ZIP, or GitHub repo." />
          <Step number="2" title="Analyze" text="Extract AppIR, screens, APIs, and logic." />
          <Step number="3" title="Generate" text="Create native and KMP scaffolds." />
          <Step number="4" title="Verify" text="Show trace, reports, ZIP, and build checks." />
        </div>
      </section>

      <section className="mx-auto grid max-w-6xl gap-4 px-6 pb-8 md:grid-cols-5">
        <Feature icon={<GitBranch size={20} />} title="AppIR" text="Typed intermediate representation for every source framework." />
        <Feature icon={<Boxes size={20} />} title="KMP Advisor" text="Finds shared business logic candidates and native boundaries." />
        <Feature icon={<BrainCircuit size={20} />} title="Agent Trace" text="Auditable timeline of analysis, planning, generation, and verification." />
        <Feature icon={<ShieldCheck size={20} />} title="Build Verification" text="Structural checks on Windows, Xcode-ready checks on macOS." />
        <Feature icon={<Sparkles size={20} />} title="MCP-ready tools" text="Internal tools described for future agent orchestration." />
      </section>

      <section className="mx-auto max-w-6xl px-6 pb-12">
        <div className="rounded-md border border-slate-200 bg-white p-5">
          <h2 className="text-lg font-semibold text-ink">Supported MVP scope</h2>
          <p className="mt-2 text-sm leading-6 text-steel">
            Basic to medium apps: login, onboarding, dashboards, tab navigation, list/detail, forms, profile/settings,
            API-driven screens, basic local storage, validation, and business rules. Complex payments, maps, camera,
            background services, hardware integrations, and pixel-perfect animation parity are explicitly manual review zones.
          </p>
        </div>
      </section>
    </main>
  );
}

function Step({ number, title, text }: { number: string; title: string; text: string }) {
  return (
    <div className="rounded-md border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex h-8 w-8 items-center justify-center rounded-full bg-ink text-sm font-semibold text-white">{number}</div>
      <h2 className="mt-3 text-base font-semibold text-ink">{title}</h2>
      <p className="mt-2 text-sm leading-6 text-steel">{text}</p>
    </div>
  );
}

function Feature({ icon, title, text }: { icon: React.ReactNode; title: string; text: string }) {
  return (
    <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
      <div className="text-signal">{icon}</div>
      <h2 className="mt-3 text-base font-semibold text-ink">{title}</h2>
      <p className="mt-2 text-sm leading-6 text-steel">{text}</p>
    </div>
  );
}

function Badge({ children }: { children: React.ReactNode }) {
  return <span className="rounded-md bg-[#eef7f8] px-2 py-1 text-xs font-semibold text-ink ring-1 ring-cyan-100">{children}</span>;
}
