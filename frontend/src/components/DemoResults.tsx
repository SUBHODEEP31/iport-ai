"use client";

import type React from "react";
import { useState } from "react";
import { getDownloadUrl } from "@/lib/api";
import type {
  AgentExecutionPlan,
  AppIR,
  BuildVerificationResponse,
  FileTreeNode,
  JobRecord,
  MigrationPlan,
  ScreenshotUIMap,
  ToolDefinition,
  ToolchainStatus,
  TraceResponse
} from "@/lib/types";
import { AgentObservability } from "@/components/AgentObservability";
import { AgentToolsPanel } from "@/components/AgentToolsPanel";
import { AnalysisSummary } from "@/components/AnalysisSummary";
import { BuildVerificationPanel, SelfRepairPanel, SystemCapabilityPanel } from "@/components/BuildVerificationPanels";
import { GeneratedRepoPreview } from "@/components/GeneratedRepoPreview";
import { MigrationPlanView } from "@/components/MigrationPlanView";
import { ReportViewer } from "@/components/ReportViewer";
import { ScreenshotAnalysisSummary } from "@/components/ScreenshotAnalysisSummary";
import { StatusBadge } from "@/components/StatusBadge";

type ScreenshotMapPayload = {
  screenshots?: ScreenshotUIMap[];
};

type DemoResultsProps = {
  job?: JobRecord | null;
  appIR?: AppIR;
  plan?: MigrationPlan;
  screenshotMap?: ScreenshotMapPayload;
  generatedTree?: FileTreeNode;
  toolchain?: ToolchainStatus;
  buildVerification?: BuildVerificationResponse;
  traceResponse?: TraceResponse;
  agentTools?: ToolDefinition[];
  executionPlan?: AgentExecutionPlan;
  reports?: Record<string, unknown>;
};

const tabs = [
  "Overview",
  "Source Analysis",
  "UI Parity",
  "Migration Plan",
  "Generated Repo",
  "Build Verification",
  "Agent Trace",
  "Reports",
  "MCP Tools"
] as const;

type TabName = (typeof tabs)[number];

export function DemoResults(props: DemoResultsProps) {
  const [activeTab, setActiveTab] = useState<TabName>("Overview");
  const hasRun = Boolean(props.job || props.appIR || props.plan || props.reports);

  if (!hasRun) {
    return null;
  }

  return (
    <section className="grid gap-5">
      <DemoTopSummary {...props} />
      <div className="rounded-md border border-slate-200 bg-white p-2 shadow-sm">
        <div className="flex gap-2 overflow-x-auto">
          {tabs.map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setActiveTab(tab)}
              className={`whitespace-nowrap rounded-md px-3 py-2 text-sm font-semibold transition ${
                activeTab === tab ? "bg-ink text-white" : "text-steel hover:bg-mist hover:text-ink"
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>
      <div className="grid gap-5">
        {activeTab === "Overview" ? <OverviewTab {...props} /> : null}
        {activeTab === "Source Analysis" ? <SourceAnalysisTab appIR={props.appIR} screenshotMap={props.screenshotMap} reports={props.reports} /> : null}
        {activeTab === "UI Parity" ? <UIParityPanel reports={props.reports} /> : null}
        {activeTab === "Migration Plan" ? <MigrationPlanView plan={props.plan} /> : null}
        {activeTab === "Generated Repo" ? <GeneratedRepoTab job={props.job} generatedTree={props.generatedTree} /> : null}
        {activeTab === "Build Verification" ? <BuildTab toolchain={props.toolchain} buildVerification={props.buildVerification} /> : null}
        {activeTab === "Agent Trace" ? <AgentTraceTab traceResponse={props.traceResponse} /> : null}
        {activeTab === "Reports" ? <ReportViewer reports={props.reports} /> : null}
        {activeTab === "MCP Tools" ? <AgentToolsPanel tools={props.agentTools} plan={props.executionPlan} /> : null}
      </div>
    </section>
  );
}

function DemoTopSummary({
  job,
  appIR,
  plan,
  reports,
  buildVerification
}: DemoResultsProps) {
  const generatedFiles = generatedFileCount(reports);
  const kmpCandidates = (appIR?.kmp_candidates?.length ?? plan?.kmp_plan.reusable_modules.length ?? 0);
  const buildStatus = buildVerification?.build_report.overall_status ?? "skipped";
  const aiStatus = aiProviderStatus(job);
  const quality = reports?.["quality_score.json"] as Record<string, number> | undefined;
  const uiParity = reports?.["UI_PARITY_REPORT.json"] as Record<string, number> | undefined;
  const memory = reports?.["memory_patterns_used.json"] as { patterns?: unknown[] } | undefined;

  return (
    <section className="overflow-hidden rounded-lg border border-cyan-100 bg-gradient-to-br from-[#ecfeff] via-white to-[#f8fafc] p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-xs font-semibold uppercase text-signal">Final MVP Summary</div>
          <h2 className="mt-1 text-2xl font-semibold text-ink">Evidence-backed native migration for normal apps</h2>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-steel">
            For normal apps, PortPilot creates a functional native scaffold with approximate UI parity, KMP guidance,
            build-readiness checks, memory retrieval, and hallucination-guarded reports.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusBadge label={job?.status ?? "pending"} />
          {job?.status === "generated" ? (
            <a href={getDownloadUrl(job.job_id)} className="rounded-md bg-ink px-3 py-2 text-sm font-semibold text-white">
              Download ZIP
            </a>
          ) : null}
        </div>
      </div>
      <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-7">
        <SummaryMetric label="Feature coverage" value={`${Math.round((quality?.feature_coverage ?? quality?.overall_score ?? 0) * 100)}%`} />
        <SummaryMetric label="UI parity" value={`${Math.round((uiParity?.estimated_ui_similarity ?? quality?.ui_parity_estimate ?? 0) * 100)}%`} />
        <SummaryMetric label="Build readiness" value={<StatusBadge label={displayStatus(buildStatus)} />} />
        <SummaryMetric label="AI provider" value={<StatusBadge label={aiStatus.label} tone={aiStatus.tone} />} />
        <SummaryMetric label="Memory used" value={String(memory?.patterns?.length ?? 0)} />
        <SummaryMetric label="Human items" value={String(quality?.human_intervention_count ?? plan?.human_intervention_items.length ?? 0)} />
        <SummaryMetric label="Generated files" value={String(generatedFiles)} />
      </div>
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <SummaryMetric label="Source type" value={appIR?.detected_source_type ?? job?.input.source_type ?? "pending"} />
        <SummaryMetric label="Target type" value={plan?.target_type ?? job?.input.target ?? "pending"} />
        <SummaryMetric label="Screens" value={String(appIR?.screens.length ?? 0)} />
        <SummaryMetric label="KMP candidates" value={String(kmpCandidates)} />
        <SummaryMetric label="Hallucination risk" value={`${Math.round((quality?.hallucination_risk_score ?? 0) * 100)}%`} />
      </div>
    </section>
  );
}

function OverviewTab(props: DemoResultsProps) {
  return (
    <section className="grid gap-5">
      <div className="grid gap-5 lg:grid-cols-[1fr_.9fr]">
        <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">What happened</h2>
          <div className="mt-4 grid gap-3">
            <FlowItem title="1. Source analysis" text="Repo structure, screens, models, APIs, dependencies, business logic, and screenshots were normalized into AppIR." status={props.appIR ? "Passed" : "Skipped"} />
            <FlowItem title="2. Migration planning" text="The planner selected a target strategy, created KMP recommendations, and listed human intervention items." status={props.plan ? "Passed" : "Skipped"} />
            <FlowItem title="3. Generated scaffold" text="PortPilot wrote reviewable SwiftUI/Kotlin/KMP files and a generated repo manifest." status={props.generatedTree ? "Passed" : "Skipped"} />
            <FlowItem title="4. Verification" text="The verifier checked generated structure and records whether real builds were skipped or structural only." status={displayStatus(props.buildVerification?.build_report.overall_status ?? "skipped")} />
          </div>
        </div>
        <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">Run status</h2>
          <div className="mt-4 grid gap-3 text-sm">
            <StatusLine label="Job" value={props.job?.status ?? "pending"} />
            <StatusLine label="AI" value={aiProviderStatus(props.job).label} />
            <StatusLine label="Planner AI" value={props.job?.ai_planner_status ?? "skipped"} />
            <StatusLine label="KMP AI" value={props.job?.ai_kmp_status ?? "skipped"} />
            <StatusLine label="Report AI" value={props.job?.ai_report_status ?? "skipped"} />
            <StatusLine label="Build verification" value={displayStatus(props.buildVerification?.build_report.overall_status ?? "skipped")} />
          </div>
        </div>
      </div>
      <EvaluationPanels reports={props.reports} />
    </section>
  );
}

function SourceAnalysisTab({ appIR, screenshotMap, reports }: { appIR?: AppIR; screenshotMap?: ScreenshotMapPayload; reports?: Record<string, unknown> }) {
  return (
    <div className="grid gap-5">
      <AnalysisSummary appIR={appIR} />
      <ScreenshotAnalysisSummary payload={screenshotMap} />
      <VisionPanel reports={reports} />
    </div>
  );
}

function GeneratedRepoTab({ job, generatedTree }: { job?: JobRecord | null; generatedTree?: FileTreeNode }) {
  if (!job || job.status !== "generated") {
    return <EmptyPanel title="Generated Repo" text="Generate the migration to preview files and download the ZIP." />;
  }
  return <GeneratedRepoPreview jobId={job.job_id} tree={generatedTree} />;
}

function BuildTab({ toolchain, buildVerification }: { toolchain?: ToolchainStatus; buildVerification?: BuildVerificationResponse }) {
  if (!toolchain && !buildVerification) {
    return <EmptyPanel title="Build Verification" text="Build verification appears after generation." />;
  }
  return (
    <div className="grid gap-5">
      <SystemCapabilityPanel toolchain={toolchain} />
      <BuildVerificationPanel response={buildVerification} />
      <SelfRepairPanel response={buildVerification} />
    </div>
  );
}

function AgentTraceTab({ traceResponse }: { traceResponse?: TraceResponse }) {
  if (!traceResponse) {
    return <EmptyPanel title="Agent Trace" text="Trace events appear after analysis or generation." />;
  }
  return <AgentObservability traceResponse={traceResponse} />;
}

function SummaryMetric({ label, value }: { label: string; value: string | React.ReactNode }) {
  return (
    <div className="rounded-md bg-[#f8fbfc] p-3">
      <div className="text-xs font-semibold uppercase text-slate-500">{label}</div>
      <div className="mt-2 text-lg font-semibold text-ink">{value}</div>
    </div>
  );
}

function FlowItem({ title, text, status }: { title: string; text: string; status: string }) {
  return (
    <div className="grid gap-3 rounded-md bg-[#f8fbfc] p-3 sm:grid-cols-[1fr_auto] sm:items-start">
      <div>
        <div className="font-semibold text-ink">{title}</div>
        <p className="mt-1 text-sm leading-6 text-steel">{text}</p>
      </div>
      <StatusBadge label={status} />
    </div>
  );
}

function StatusLine({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-md bg-[#f8fbfc] p-3">
      <span className="font-medium text-ink">{label}</span>
      <StatusBadge label={displayStatus(value)} />
    </div>
  );
}

function EvaluationPanels({ reports }: { reports?: Record<string, unknown> }) {
  const quality = reports?.["quality_score.json"] as Record<string, number> | undefined;
  const memory = reports?.["memory_patterns_used.json"] as { patterns?: { similarity_score: number; match_reasons?: string[]; pattern: { source_framework: string; target_framework: string } }[] } | undefined;
  const guard = reports?.["hallucination_guard.json"] as {
    risk_items?: { item_type: string; name: string; reason: string }[];
    evidence_backed_items?: string[];
    summary?: string;
  } | undefined;
  if (!quality && !memory && !guard) {
    return null;
  }
  const risks = guard?.risk_items ?? [];
  const evidence = guard?.evidence_backed_items ?? [];
  return (
    <div className="grid gap-5 lg:grid-cols-4">
      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">Quality Score</h2>
        <div className="mt-3 text-4xl font-semibold text-ink">{Math.round((quality?.overall_score ?? 0) * 100)}%</div>
        <div className="mt-4 grid gap-2 text-sm text-steel">
          <div>Build readiness: {Math.round((quality?.build_readiness_score ?? 0) * 100)}%</div>
          <div>KMP quality: {Math.round((quality?.kmp_candidate_quality ?? 0) * 100)}%</div>
          <div>Human items: {quality?.human_intervention_count ?? 0}</div>
        </div>
      </div>
      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">Memory Used</h2>
        <div className="mt-3 grid gap-2 text-sm text-steel">
          {(memory?.patterns ?? []).length ? (memory?.patterns ?? []).map((item, index) => (
            <div key={`${item.pattern.source_framework}-${index}`} className="rounded-md bg-[#f8fbfc] p-2">
              {item.pattern.source_framework} to {item.pattern.target_framework} - {Math.round(item.similarity_score * 100)}%
            </div>
          )) : <div>No prior patterns used.</div>}
        </div>
      </div>
      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">Hallucination Guard</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          <StatusBadge label={risks.length ? "Warning" : "Passed"} />
          <StatusBadge label={`${risks.length} risks`} />
        </div>
        <p className="mt-3 text-sm leading-6 text-steel">{guard?.summary ?? "Evidence check pending."}</p>
      </div>
      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">Evidence Coverage</h2>
        <div className="mt-3 text-4xl font-semibold text-ink">{evidence.length}</div>
        <p className="mt-3 text-sm leading-6 text-steel">Generated items tied back to AppIR, screenshot map, or detected endpoints.</p>
      </div>
    </div>
  );
}

function VisionPanel({ reports }: { reports?: Record<string, unknown> }) {
  const vision = reports?.["screenshot_vision_map.json"] as {
    screenshots?: {
      screenshot_path: string;
      screen_type: string;
      extracted_text?: string[];
      ui_components?: { type: string; label?: string; confidence: number }[];
      confidence: number;
      limitations?: string[];
    }[];
  } | undefined;
  const screenshots = vision?.screenshots ?? [];
  return (
    <section className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-ink">Vision UI Map</h2>
          <p className="mt-1 text-sm text-steel">AI vision is optional; local screenshot metadata is used whenever vision is disabled or unavailable.</p>
        </div>
        <StatusBadge label={screenshots.length ? "Passed" : "Skipped"} />
      </div>
      <div className="mt-4 grid gap-3">
        {screenshots.length ? screenshots.map((item) => (
          <div key={item.screenshot_path} className="rounded-md bg-[#f8fbfc] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold text-ink">{item.screenshot_path}</div>
              <StatusBadge label={`${Math.round(item.confidence * 100)}% confidence`} />
            </div>
            <div className="mt-2 text-sm text-steel">Type: {item.screen_type}</div>
            <div className="mt-3 flex flex-wrap gap-2">
              {(item.ui_components ?? []).map((component, index) => (
                <span key={`${component.type}-${index}`} className="rounded-md bg-white px-2 py-1 text-xs font-medium text-steel ring-1 ring-slate-200">
                  {component.type}{component.label ? `: ${component.label}` : ""}
                </span>
              ))}
            </div>
            {item.extracted_text?.length ? <div className="mt-3 text-sm text-steel">Text: {item.extracted_text.join(", ")}</div> : null}
            {item.limitations?.length ? <div className="mt-2 text-xs text-amberline">{item.limitations.slice(0, 2).join(" ")}</div> : null}
          </div>
        )) : <div className="text-sm text-steel">No vision map is available for this job.</div>}
      </div>
    </section>
  );
}

function UIParityPanel({ reports }: { reports?: Record<string, unknown> }) {
  const parity = reports?.["UI_PARITY_REPORT.json"] as {
    estimated_ui_similarity?: number;
    screen_coverage?: number;
    component_coverage?: number;
    text_coverage?: number;
    design_token_coverage?: number;
    matched_components?: string[];
    missing_components?: string[];
    manual_polish_items?: string[];
  } | undefined;
  if (!parity) {
    return <EmptyPanel title="UI Parity" text="UI parity is estimated after generation from AppIR, screenshots, and vision maps." />;
  }
  return (
    <section className="grid gap-5 lg:grid-cols-[.8fr_1.2fr]">
      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">UI Parity Estimate</h2>
        <div className="mt-3 text-5xl font-semibold text-ink">{Math.round((parity.estimated_ui_similarity ?? 0) * 100)}%</div>
        <p className="mt-3 text-sm leading-6 text-steel">Estimated parity for normal/basic screens. This is not pixel-perfect comparison unless simulator screenshots are available.</p>
        <div className="mt-4 grid gap-3">
          <ScoreBar label="Screens" value={parity.screen_coverage ?? 0} />
          <ScoreBar label="Components" value={parity.component_coverage ?? 0} />
          <ScoreBar label="Text" value={parity.text_coverage ?? 0} />
          <ScoreBar label="Design tokens" value={parity.design_token_coverage ?? 0} />
        </div>
      </div>
      <div className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">Matched and Manual Polish</h2>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <SimpleList title="Matched components" items={parity.matched_components ?? []} />
          <SimpleList title="Missing components" items={parity.missing_components ?? []} />
          <SimpleList title="Manual polish items" items={parity.manual_polish_items ?? []} />
        </div>
      </div>
    </section>
  );
}

function ScoreBar({ label, value }: { label: string; value: number }) {
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <div>
      <div className="mb-2 flex justify-between text-sm">
        <span className="font-medium text-ink">{label}</span>
        <span className="text-steel">{pct}%</span>
      </div>
      <div className="h-2 rounded-full bg-slate-100">
        <div className="h-2 rounded-full bg-signal" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function SimpleList({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <h3 className="text-sm font-semibold text-ink">{title}</h3>
      <ul className="mt-2 grid gap-1 text-sm text-steel">
        {(items.length ? items.slice(0, 12) : ["None recorded"]).map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}
      </ul>
    </div>
  );
}

function EmptyPanel({ title, text }: { title: string; text: string }) {
  return <section className="rounded-md border border-dashed border-slate-300 bg-white p-5 text-sm text-steel"><span className="font-semibold text-ink">{title}:</span> {text}</section>;
}

function generatedFileCount(reports?: Record<string, unknown>) {
  const manifest = reports?.["generated_repo_manifest.json"] as { files?: unknown[] } | undefined;
  return manifest?.files?.length ?? 0;
}

function displayStatus(status: string) {
  return status.replace(/_/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());
}

function aiProviderStatus(job?: JobRecord | null): { label: string; tone: "ai" | "fallback" | "skipped" | "neutral" | "warning" } {
  if (!job) return { label: "Skipped", tone: "skipped" };
  const provider = job.ai_provider_used ?? job.ai_mode_used ?? "deterministic";
  const statuses = [job.ai_planner_status, job.ai_kmp_status, job.ai_report_status].filter(Boolean);
  if (provider !== "deterministic" && statuses.some((status) => status === "success")) {
    return { label: `AI Enhanced (${provider})`, tone: "ai" };
  }
  if (statuses.some((status) => status === "fallback" || status === "failed") || provider === "deterministic") {
    return { label: "Deterministic Fallback", tone: "fallback" };
  }
  return { label: provider, tone: "neutral" };
}
