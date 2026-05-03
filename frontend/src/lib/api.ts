import type {
  AgentExecutionPlan,
  AgentToolsResponse,
  BuildVerificationResponse,
  FileTreeNode,
  GeneratedFilePreview,
  JobActionInput,
  JobRecord,
  ReportsResponse,
  ToolchainStatus,
  TraceResponse
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {})
    }
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Request failed: ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export function analyzeMigration(input: JobActionInput): Promise<JobRecord> {
  return request<JobRecord>("/jobs/analyze", {
    method: "POST",
    body: JSON.stringify(input)
  });
}

export function planMigration(input: JobActionInput): Promise<JobRecord> {
  return request<JobRecord>("/jobs/plan", {
    method: "POST",
    body: JSON.stringify(input)
  });
}

export function generateMigration(input: JobActionInput): Promise<JobRecord> {
  return request<JobRecord>("/jobs/generate", {
    method: "POST",
    body: JSON.stringify(input)
  });
}

export function getJob(jobId: string): Promise<JobRecord> {
  return request<JobRecord>(`/jobs/${jobId}`);
}

export function getReports(jobId: string): Promise<ReportsResponse> {
  return request<ReportsResponse>(`/jobs/${jobId}/reports`);
}

export function getTrace(jobId: string): Promise<TraceResponse> {
  return request<TraceResponse>(`/jobs/${jobId}/trace`);
}

export function getGeneratedTree(jobId: string): Promise<FileTreeNode> {
  return request<FileTreeNode>(`/jobs/${jobId}/generated-tree`);
}

export function getGeneratedFile(jobId: string, path: string): Promise<GeneratedFilePreview> {
  return request<GeneratedFilePreview>(`/jobs/${jobId}/generated-file?path=${encodeURIComponent(path)}`);
}

export function getDownloadUrl(jobId: string): string {
  return `${API_BASE}/jobs/${jobId}/download`;
}

export function getToolchain(): Promise<ToolchainStatus> {
  return request<ToolchainStatus>("/system/toolchain");
}

export function getBuildVerification(jobId: string): Promise<BuildVerificationResponse> {
  return request<BuildVerificationResponse>(`/jobs/${jobId}/build-verification`);
}

export function getAgentTools(): Promise<AgentToolsResponse> {
  return request<AgentToolsResponse>("/agents/tools");
}

export function getAgentExecutionPlan(): Promise<AgentExecutionPlan> {
  return request<AgentExecutionPlan>("/agents/execution-plan");
}
