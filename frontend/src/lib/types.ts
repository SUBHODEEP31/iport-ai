export type SourceInputType = "github_url" | "zip_path" | "local_path";
export type MigrationTarget =
  | "ios_swiftui"
  | "android_kotlin"
  | "flutter_to_ios"
  | "flutter_to_android"
  | "kmp_helper";

export type JobInput = {
  source_type: SourceInputType;
  source_location: string;
  screenshots: string[];
  target: MigrationTarget;
  notes?: string;
  force_refresh?: boolean;
};

export type JobActionInput = JobInput & {
  job_id?: string;
};

export type JobRecord = {
  job_id: string;
  status: "created" | "analyzed" | "planned" | "generated" | "failed";
  input: JobInput;
  output_dir: string;
  message: string;
  original_source_location?: string | null;
  resolved_source_path?: string | null;
  ingestion_method?: string | null;
  clone_status?: string | null;
  clone_error?: string | null;
  ai_mode_used?: "deterministic" | "ai_enhanced" | "ai_failed_fallback" | string;
  ai_status?: string;
  ai_error?: string | null;
  ai_mode_requested?: string;
  ai_provider_primary?: string;
  ai_provider_used?: string;
  ai_model_used?: string;
  ai_planner_status?: string;
  ai_kmp_status?: string;
  ai_report_status?: string;
  ai_fallback_chain?: string[];
  ai_error_summary?: string | null;
  build_verification_status?: string;
  ios_build_status?: string;
  android_build_status?: string;
  kmp_build_status?: string;
  self_repair_status?: string;
  repair_attempts_used?: number;
};

export type UIComponent = {
  type: string;
  label?: string | null;
  confidence: number;
  position_hint?: string | null;
  style_hint?: string | null;
};

export type ComposeUINode = {
  type: string;
  label?: string | null;
  source_function?: string | null;
  action?: string | null;
  state_binding?: string | null;
  route?: string | null;
  evidence: string[];
  children: ComposeUINode[];
};

export type ComposeUITree = {
  screen_name: string;
  source_file: string;
  function_name: string;
  role: string;
  route?: string | null;
  state_reads: string[];
  actions: string[];
  root: ComposeUINode;
};

export type ScreenshotUIMap = {
  screenshot_path: string;
  inferred_screen_name: string;
  width?: number | null;
  height?: number | null;
  orientation: string;
  dominant_colors: string[];
  detected_text: string[];
  inferred_screen_type: string;
  inferred_components: UIComponent[];
  components: UIComponent[];
  confidence: number;
  notes: string[];
};

export type Screen = {
  name: string;
  type: string;
  role?: string;
  source_files: string[];
  route?: string | null;
  ui_components: UIComponent[];
  compose_ui_tree?: ComposeUINode[];
  data_dependencies: string[];
};

export type AppIR = {
  app_name: string;
  detected_source_type: string;
  source_grounded_translation?: boolean;
  source_frameworks: string[];
  screens: Screen[];
  compose_ui_tree?: ComposeUITree[];
  api_endpoints: { method: string; path: string }[];
  dependencies: { name: string; version?: string | null }[];
  view_models?: string[];
  repositories?: string[];
  use_cases?: string[];
  database_entities?: string[];
  state_management?: string[];
  business_logic_items?: string[];
  platform_risks?: string[];
  permissions: string[];
  platform_features: string[];
  risk_items: string[];
  kmp_candidates?: string[];
};

export type MigrationPlan = {
  source_type: string;
  target_type: string;
  recommended_strategy: string;
  rationale: string[];
  generated_targets: string[];
  unsupported_features: string[];
  human_intervention_items: string[];
  confidence_score: number;
  kmp_plan: {
    should_use_kmp: boolean;
    reusable_modules: string[];
    keep_native_modules: string[];
    risks: string[];
    explanation: string;
  };
};

export type ReportsResponse = {
  job: JobRecord;
  reports: Record<string, unknown>;
};

export type AgentStepEvent = {
  step_name: string;
  agent_name: string;
  status: "pending" | "running" | "success" | "failed" | "fallback";
  started_at?: string | null;
  ended_at?: string | null;
  duration_ms?: number | null;
  input_summary?: string | null;
  output_summary?: string | null;
  error_summary?: string | null;
  provider_used?: string | null;
  model_used?: string | null;
};

export type AgentTrace = {
  job_id: string;
  events: AgentStepEvent[];
  started_at?: string | null;
  updated_at?: string | null;
  total_duration_ms: number;
};

export type OptimizationMetrics = {
  files_scanned: number;
  screens_detected: number;
  models_detected: number;
  endpoints_detected: number;
  dependencies_detected: number;
  kmp_candidates_count: number;
  generated_files_count: number;
  unsupported_features_count: number;
  human_intervention_count: number;
  screen_coverage_score: number;
  model_coverage_score: number;
  api_coverage_score: number;
  parity_score: number;
  total_runtime_ms: number;
  build_checks_count?: number;
  build_failures_count?: number;
  repair_attempts_count?: number;
};

export type TraceResponse = {
  trace: AgentTrace;
  metrics: OptimizationMetrics;
  ai_metadata: {
    ai_mode_requested?: string;
    ai_provider_primary?: string;
    ai_provider_used?: string;
    ai_model_used?: string;
    ai_planner_status?: string;
    ai_kmp_status?: string;
    ai_report_status?: string;
    ai_fallback_chain?: string[];
    ai_error_summary?: string | null;
  };
};

export type FileTreeNode = {
  name: string;
  path: string;
  type: "file" | "directory";
  size_bytes: number;
  children?: FileTreeNode[];
};

export type GeneratedFilePreview = {
  path: string;
  size_bytes: number;
  content: string;
};

export type ToolchainStatus = {
  os_name: string;
  os_raw: string;
  architecture: string;
  python_version: string;
  is_windows: boolean;
  is_macos: boolean;
  is_linux: boolean;
  git_available: boolean;
  java_available: boolean;
  gradle_available: boolean;
  xcodebuild_available: boolean;
  xcrun_available: boolean;
  ios_simulator_available: boolean;
  android_build_possible: boolean;
  ios_build_possible: boolean;
  kmp_build_possible: boolean;
  warnings: string[];
  detected_at: string;
};

export type BuildCheck = {
  name: string;
  target: string;
  status: string;
  message: string;
  file_path?: string | null;
  command?: string | null;
  stdout_tail?: string | null;
  stderr_tail?: string | null;
  duration_ms?: number | null;
};

export type BuildVerificationReport = {
  job_id: string;
  overall_status: string;
  os_name: string;
  target_platforms_checked: string[];
  swiftui_status: string;
  kotlin_status: string;
  kmp_status: string;
  checks: BuildCheck[];
  xcode_available: boolean;
  simulator_available: boolean;
  build_commands_enabled: boolean;
  self_repair_enabled: boolean;
  repair_attempts_used: number;
  human_message: string;
  requires_human_action: boolean;
  created_at: string;
  screenshot_path?: string | null;
};

export type RepairReport = {
  enabled: boolean;
  attempts: {
    attempt_number: number;
    status: string;
    error_summary?: string | null;
    files_modified: string[];
    errors_fixed?: string[];
    model_provider?: string | null;
    model_used?: string | null;
    message: string;
  }[];
  final_status: string;
  remaining_errors: string[];
  human_intervention_required: string[];
};

export type BuildVerificationResponse = {
  build_report: BuildVerificationReport;
  repair_report?: RepairReport;
};

export type ToolDefinition = {
  name: string;
  description: string;
  category: string;
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
  risk_level: "safe" | "medium" | "high";
  requires_human_approval: boolean;
  callable_path: string;
  mcp_ready: boolean;
  enabled: boolean;
};

export type AgentToolsResponse = {
  tools: ToolDefinition[];
};

export type AgentToolPlanStep = {
  order: number;
  step_name: string;
  tool_name: string;
  reason: string;
  risk_level: "safe" | "medium" | "high";
  requires_human_approval: boolean;
  category?: string | null;
};

export type AgentExecutionPlan = {
  plan_name: string;
  steps: AgentToolPlanStep[];
  created_at: string;
};

export type McpManifestResponse = {
  name: string;
  version: string;
  mcp_server_implemented: boolean;
  mcp_ready: boolean;
  description: string;
  generated_at: string;
  tools: ToolDefinition[];
  safety: Record<string, unknown>;
};
