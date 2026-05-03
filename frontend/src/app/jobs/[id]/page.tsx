"use client";

import Link from "next/link";
import { use, useEffect, useMemo, useState } from "react";
import { getAgentExecutionPlan, getAgentTools, getBuildVerification, getGeneratedTree, getReports, getToolchain, getTrace } from "@/lib/api";
import type { AgentExecutionPlan, AppIR, BuildVerificationResponse, FileTreeNode, JobRecord, MigrationPlan, ScreenshotUIMap, ToolDefinition, ToolchainStatus, TraceResponse } from "@/lib/types";
import { DemoResults } from "@/components/DemoResults";
import { StatusBadge } from "@/components/StatusBadge";

export default function JobPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [job, setJob] = useState<JobRecord | null>(null);
  const [reports, setReports] = useState<Record<string, unknown>>();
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
    getReports(id)
      .then((response) => {
        setJob(response.job);
        setReports(response.reports);
        return Promise.all([
          getTrace(id),
          response.job.status === "generated" ? getGeneratedTree(id) : Promise.resolve(undefined),
          response.job.status === "generated" ? getToolchain() : Promise.resolve(undefined),
          response.job.status === "generated" ? getBuildVerification(id).catch(() => undefined) : Promise.resolve(undefined),
          getAgentTools(),
          getAgentExecutionPlan(),
        ]);
      })
      .then(([trace, tree, capabilities, build, tools, managerPlan]) => {
        setTraceResponse(trace);
        setGeneratedTree(tree);
        setToolchain(capabilities);
        setBuildVerification(build);
        setAgentTools(tools.tools);
        setExecutionPlan(managerPlan);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Unable to load job."));
  }, [id]);

  return (
    <main className="min-h-screen bg-[#f7fafb]">
      <div className="mx-auto grid max-w-6xl gap-5 px-6 py-8">
        <div>
          <Link href="/new-migration" className="text-sm font-medium text-signal">
            New migration
          </Link>
          <h1 className="mt-2 text-3xl font-semibold text-ink">Job {id}</h1>
          {job ? <p className="mt-2 text-sm text-steel">{job.status}: {job.message}</p> : null}
        </div>
        {error ? <div className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div> : null}
        {job ? <JobHeader job={job} /> : null}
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
    </main>
  );
}

function JobHeader({ job }: { job: JobRecord }) {
  return (
    <section className="rounded-md border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-sm font-semibold text-ink">Job status</div>
          <p className="mt-1 text-sm text-steel">{job.message}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusBadge label={job.status} />
          <StatusBadge label={job.ai_provider_used === "deterministic" ? "Deterministic Fallback" : `AI Enhanced (${job.ai_provider_used ?? "off"})`} />
        </div>
      </div>
      {job.ai_error_summary ? <div className="text-amberline">AI note: {job.ai_error_summary}</div> : null}
    </section>
  );
}
