"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { analyzeMigration, generateMigration, getAgentExecutionPlan, getAgentTools, getBuildVerification, getGeneratedTree, getReports, getToolchain, getTrace, planMigration } from "@/lib/api";
import type { AgentExecutionPlan, AppIR, BuildVerificationResponse, FileTreeNode, JobInput, JobRecord, MigrationPlan, ScreenshotUIMap, ToolDefinition, ToolchainStatus, TraceResponse } from "@/lib/types";
import { DemoResults } from "@/components/DemoResults";
import { StatusBadge } from "@/components/StatusBadge";
import { UploadPanel } from "@/components/UploadPanel";

export default function NewMigrationPage() {
  const [input, setInput] = useState<JobInput>({
    source_type: "local_path",
    source_location: "",
    screenshots: [],
    target: "ios_swiftui",
    notes: "",
    force_refresh: false
  });
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<JobRecord | null>(null);
  const [reports, setReports] = useState<Record<string, unknown> | undefined>();
  const [traceResponse, setTraceResponse] = useState<TraceResponse>();
  const [generatedTree, setGeneratedTree] = useState<FileTreeNode>();
  const [toolchain, setToolchain] = useState<ToolchainStatus>();
  const [buildVerification, setBuildVerification] = useState<BuildVerificationResponse>();
  const [agentTools, setAgentTools] = useState<ToolDefinition[]>();
  const [executionPlan, setExecutionPlan] = useState<AgentExecutionPlan>();
  const [error, setError] = useState<string | null>(null);

  const appIR = useMemo(() => reports?.["app_ir.json"] as AppIR | undefined, [reports]);
  const plan = useMemo(() => reports?.["migration_plan.json"] as MigrationPlan | undefined, [reports]);
  const screenshotMap = useMemo(() => reports?.["screenshot_ui_map.json"] as { screenshots?: ScreenshotUIMap[] } | undefined, [reports]);

  useEffect(() => {
    Promise.all([getAgentTools(), getAgentExecutionPlan()])
      .then(([tools, managerPlan]) => {
        setAgentTools(tools.tools);
        setExecutionPlan(managerPlan);
      })
      .catch(() => undefined);
  }, []);

  async function refreshReports(jobId: string) {
    const loaded = await getReports(jobId);
    setReports(loaded.reports);
    setJob(loaded.job);
    setTraceResponse(await getTrace(jobId));
    if (loaded.job.status === "generated") {
      const [tree, capabilities, build] = await Promise.all([
        getGeneratedTree(jobId),
        getToolchain(),
        getBuildVerification(jobId).catch(() => undefined)
      ]);
      setGeneratedTree(tree);
      setToolchain(capabilities);
      setBuildVerification(build);
    }
  }

  async function analyze() {
    setBusy(true);
    setError(null);
    try {
      const updated = await analyzeMigration(job ? { ...input, job_id: job.job_id } : input);
      setJob(updated);
      await refreshReports(updated.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed.");
    } finally {
      setBusy(false);
    }
  }

  async function planMigrationStep() {
    if (!job) {
      await analyze();
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await planMigration({ ...input, job_id: job.job_id });
      setJob(updated);
      await refreshReports(updated.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Planning failed.");
    } finally {
      setBusy(false);
    }
  }

  async function generateMigrationStep() {
    setBusy(true);
    setError(null);
    try {
      const currentJob = job ?? (await analyzeMigration(input));
      const updated = await generateMigration({ ...input, job_id: currentJob.job_id });
      setJob(updated);
      await refreshReports(updated.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed.");
    } finally {
      setBusy(false);
    }
  }

  function chooseAndroidSample() {
    setInput({
      source_type: "local_path",
      source_location: "..\\samples\\android_basic_app",
      screenshots: ["login.png", "dashboard.png"],
      target: "ios_swiftui",
      notes: "Demo sample: Android basic app to iOS SwiftUI",
      force_refresh: false
    });
    setJob(null);
    setReports(undefined);
    setTraceResponse(undefined);
    setGeneratedTree(undefined);
    setToolchain(undefined);
    setBuildVerification(undefined);
    setError(null);
  }

  function updateInput(next: JobInput) {
    setInput(next);
    setJob(null);
    setReports(undefined);
    setTraceResponse(undefined);
    setGeneratedTree(undefined);
    setToolchain(undefined);
    setBuildVerification(undefined);
    setError(null);
  }

  return (
    <main className="min-h-screen bg-[#f7fafb]">
      <div className="mx-auto max-w-6xl px-6 py-8">
        <div className="mb-6 flex items-center justify-between gap-4">
          <div>
            <Link href="/" className="text-sm font-medium text-signal">
              PortPilot AI
            </Link>
            <h1 className="mt-2 text-3xl font-semibold text-ink">New migration</h1>
          </div>
          {job ? <Link className="rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-ink" href={`/jobs/${job.job_id}`}>Open job</Link> : null}
        </div>

        <div className="grid gap-5">
          <section className="rounded-md border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-semibold text-ink">Demo path</h2>
                  <StatusBadge label={input.source_location.includes("android_basic_app") ? "Sample Ready" : "Recommended"} tone="ai" />
                </div>
                <p className="mt-1 max-w-2xl text-sm leading-6 text-steel">
                  Use the included Android app to show the complete judge flow: analyze source, plan KMP/shared logic,
                  generate SwiftUI/KMP scaffolds, verify structure, and inspect agent traces.
                </p>
              </div>
              <button
                type="button"
                onClick={chooseAndroidSample}
                className="rounded-md bg-signal px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-[#0d7f86]"
              >
                Use Sample Android App
              </button>
            </div>
            <div className="mt-5 grid gap-3 md:grid-cols-3">
              <WorkflowAction
                title="1. Analyze"
                text="Detect Android/iOS/Flutter structure and build AppIR."
                status={appIR ? "Passed" : "Pending"}
                disabled={busy || !input.source_location}
                onClick={analyze}
              />
              <WorkflowAction
                title="2. Plan"
                text="Create migration strategy and KMP recommendations."
                status={plan ? "Passed" : job ? "Ready" : "Skipped"}
                disabled={busy || !job}
                onClick={planMigrationStep}
              />
              <WorkflowAction
                title="3. Generate"
                text="Write scaffolds, reports, verification, and ZIP preview."
                status={job?.status === "generated" ? "Passed" : job ? "Ready" : "Skipped"}
                disabled={busy || !job}
                onClick={generateMigrationStep}
              />
            </div>
          </section>
          <UploadPanel input={input} busy={busy} onChange={updateInput} onSubmit={analyze} />
          {error ? <div className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div> : null}
          {job ? (
            <div className="rounded-md border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold text-ink">Current job</div>
                  <div className="mt-1 text-sm text-steel">{job.message}</div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <StatusBadge label={job.status} />
                  <StatusBadge label={job.ai_provider_used === "deterministic" ? "Deterministic Fallback" : `AI Enhanced (${job.ai_provider_used ?? "off"})`} />
                </div>
              </div>
              {job.clone_error ? <div className="text-red-700">Clone error: {job.clone_error}</div> : null}
              {job.ai_error_summary ? <div className="text-amberline">AI note: {job.ai_error_summary}</div> : null}
            </div>
          ) : null}
          <DemoResults
            job={job}
            appIR={appIR}
            plan={plan}
            screenshotMap={screenshotMap}
            generatedTree={generatedTree}
            toolchain={toolchain}
            buildVerification={buildVerification}
            traceResponse={traceResponse}
            agentTools={agentTools}
            executionPlan={executionPlan}
            reports={reports}
          />
        </div>
      </div>
    </main>
  );
}

function WorkflowAction({
  title,
  text,
  status,
  disabled,
  onClick
}: {
  title: string;
  text: string;
  status: string;
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <div className="rounded-md border border-slate-100 bg-[#f8fbfc] p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold text-ink">{title}</h3>
          <p className="mt-1 text-sm leading-6 text-steel">{text}</p>
        </div>
        <StatusBadge label={status} />
      </div>
      <button
        type="button"
        onClick={onClick}
        disabled={disabled}
        className="mt-4 w-full rounded-md bg-ink px-3 py-2 text-sm font-semibold text-white disabled:bg-slate-400"
      >
        {title.replace(/^\d+\.\s*/, "")}
      </button>
    </div>
  );
}
