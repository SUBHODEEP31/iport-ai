# Dev Testing On Windows

These commands test the local-first MVP with the included sample Android repo.

GitHub ingestion requires Git to be installed and available in `PATH`.

```powershell
git --version
```

## 1. Install backend

```powershell
cd "D:\Iport Ai\portpilot-ai\backend"
python -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
```

If you are using the globally installed Python environment instead of the venv, the current code still runs without `pydantic-settings`, but installing the backend package is the preferred path.

AI enhancement is optional. The deterministic analyzer and planner run without any AI settings.

## 2. Install frontend

```powershell
cd "D:\Iport Ai\portpilot-ai\frontend"
npm install
```

## 3. Run backend

### Deterministic mode

No `.env` file is required. This is the default:

```powershell
AI_MODE=off
```

```powershell
cd "D:\Iport Ai\portpilot-ai\backend"
.\.venv\Scripts\activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Optional Gemini mode

Create `D:\Iport Ai\portpilot-ai\backend\.env`:

```env
AI_MODE=gemini
GEMINI_API_KEY=your-gemini-key
GEMINI_MODEL=gemini-2.5-flash
AI_MAX_CONTEXT_FILES=12
```

### Optional OpenRouter mode

```env
AI_MODE=openrouter
OPENROUTER_API_KEY=your-openrouter-key
OPENROUTER_MODEL=openrouter/free
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_APP_NAME=PortPilot AI
AI_MAX_CONTEXT_FILES=12
```

### Hybrid cloud free mode

Recommended for free/student use:

```env
AI_MODE=hybrid_cloud_free
GEMINI_API_KEY=your-gemini-key
GEMINI_MODEL=gemini-2.5-flash
OPENROUTER_API_KEY=your-openrouter-key
OPENROUTER_MODEL=openrouter/free
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_APP_NAME=PortPilot AI
AI_PROVIDER_PRIORITY=gemini,openrouter,deterministic
AI_MAX_CONTEXT_FILES=12
```

This tries Gemini first, OpenRouter second, and deterministic mode last. No Ollama or local model download is required.

Optional screenshot vision mode:

```env
ENABLE_AI_VISION=true
```

Vision mode sends only screenshot images plus compact screenshot hints to Gemini/OpenRouter. It never sends full repos with screenshot calls. Missing keys, invalid JSON, rate limits, or network failures fall back to local Pillow/filename analysis.

### Optional OpenAI mode

Install the OpenAI SDK:

```powershell
cd "D:\Iport Ai\portpilot-ai\backend"
.\.venv\Scripts\activate
pip install openai
```

Create `D:\Iport Ai\portpilot-ai\backend\.env`:

```env
AI_MODE=openai
OPENAI_API_KEY=your-openai-key
OPENAI_MODEL=gpt-5.5
OPENAI_REASONING_EFFORT=medium
AI_MAX_CONTEXT_FILES=12
```

Then start the backend normally. If any selected AI provider is missing a key, hits quota/rate limits, returns invalid JSON, fails schema validation, or has a network error, jobs fall back safely. AI prompts include AppIR JSON, UI maps, deterministic migration plans, and compact selected source excerpts only; API keys must never be pasted into reports, logs, or frontend output.

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Expected:

```json
{"status":"ok","service":"portpilot-ai"}
```

## 4. Run frontend

Open a second PowerShell window:

```powershell
cd "D:\Iport Ai\portpilot-ai\frontend"
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Open:

```text
http://127.0.0.1:3000/new-migration
```

Use the `Choose sample Android app` button, then run:

1. Analyze
2. Plan
3. Generate

## 5. API workflow test

Run these commands while the backend is running.

### Sample Android app

Analyze:

```powershell
$body = @{
  source_type = "local_path"
  source_location = "D:\Iport Ai\portpilot-ai\samples\android_basic_app"
  screenshots = @("login.png", "dashboard.png")
  target = "ios_swiftui"
  notes = "Windows demo workflow"
} | ConvertTo-Json

$analyze = Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/jobs/analyze" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body

$analyze
```

Plan using the same job:

```powershell
$planBody = @{
  job_id = $analyze.job_id
  source_type = "local_path"
  source_location = "D:\Iport Ai\portpilot-ai\samples\android_basic_app"
  screenshots = @("login.png", "dashboard.png")
  target = "ios_swiftui"
  notes = "Windows demo workflow"
} | ConvertTo-Json

$plan = Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/jobs/plan" `
  -Method Post `
  -ContentType "application/json" `
  -Body $planBody

$plan
```

Check AI/deterministic mode:

```powershell
$plan.ai_mode_requested
$plan.ai_provider_used
$plan.ai_model_used
$plan.ai_planner_status
$plan.ai_kmp_status
$plan.ai_fallback_chain
$plan.ai_error_summary
```

Check screenshot analysis after planning:

```powershell
$reports = Invoke-RestMethod "http://127.0.0.1:8000/jobs/$($analyze.job_id)/reports"
$reports.reports.'screenshot_ui_map.json'.screenshots |
  Select-Object screenshot_path, width, height, orientation, inferred_screen_type, confidence

$reports.reports.'screenshot_vision_map.json'.screenshots |
  Select-Object screenshot_path, screen_type, confidence, limitations
```

Screenshot analysis is lightweight in the MVP. With Pillow installed, PortPilot extracts dimensions, orientation, dominant colors, and simple visual hints. Without Pillow, it still returns safe filename-based metadata. OCR is currently a no-op abstraction, so no paid APIs or heavy OCR dependencies are needed.

Generate using the same job:

```powershell
$generate = Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/jobs/generate" `
  -Method Post `
  -ContentType "application/json" `
  -Body $planBody

$generate
```

View reports:

```powershell
$reports = Invoke-RestMethod "http://127.0.0.1:8000/jobs/$($analyze.job_id)/reports"
$reports.reports.PSObject.Properties.Name
```

Check final MVP evaluation artifacts:

```powershell
$reports.reports.'UI_PARITY_REPORT.json'.estimated_ui_similarity
$reports.reports.'quality_score.json'.overall_score
$reports.reports.'hallucination_guard_report.json'.risk_items
$reports.reports.'memory_patterns_used.json'.patterns
```

Preview the generated repo tree:

```powershell
$tree = Invoke-RestMethod "http://127.0.0.1:8000/jobs/$($analyze.job_id)/generated-tree"
$tree.children | Select-Object name, path, type, size_bytes
```

Preview a generated text file:

```powershell
$file = Invoke-RestMethod "http://127.0.0.1:8000/jobs/$($analyze.job_id)/generated-file?path=generated/swiftui_app/ContentView.swift"
$file.path
$file.content
```

Download the generated ZIP:

```powershell
Invoke-WebRequest `
  -Uri "http://127.0.0.1:8000/jobs/$($analyze.job_id)/download" `
  -OutFile ".\portpilot-output.zip"
```

The ZIP contains generated scaffold folders and report artifacts only. It excludes `work`, source clones, `.env`, and secret-looking files. Open `generated\swiftui_app` in Xcode or copy its files into an iOS app target; open `generated\kotlin_compose_app` in Android Studio; inspect KMP shared code in `generated\kmp_shared_module\shared`. Final platform build and testing still require Xcode or Android Studio.

View system capability:

```powershell
Invoke-RestMethod "http://127.0.0.1:8000/system/toolchain"
```

View build verification:

```powershell
$build = Invoke-RestMethod "http://127.0.0.1:8000/jobs/$($analyze.job_id)/build-verification"
$build.build_report.overall_status
$build.build_report.swiftui_status
$build.build_report.kotlin_status
$build.build_report.kmp_status
$build.repair_report.final_status
```

Build verification on Windows performs structural checks and skips real iOS builds because macOS + Xcode are required. On macOS, enable real Xcode checks with:

```env
ENABLE_XCODE_VERIFICATION=true
```

Enable generated Gradle wrapper checks with:

```env
ENABLE_BUILD_COMMANDS=true
```

Enable the safe self-repair architecture with:

```env
ENABLE_SELF_REPAIR=true
MAX_REPAIR_ATTEMPTS=2
```

Structural verification checks expected files and folders. Real build verification runs only known safe commands, from generated output folders, with `shell=False` and timeouts. Self-repair cannot fix signing, missing SDK setup, unavailable simulators, real backend credentials, or platform-specific Firebase/maps/payments/camera configuration.

Remote iOS verification needs a Mac worker because deployed Linux/Windows backends cannot run Xcode. Future workers can be a Mac mini, a trusted Mac, a college lab Mac, GitHub Actions macOS, or Mac cloud. `MAC_WORKER_MODE=remote` is currently a placeholder and does not send secrets.

View the agent trace and metrics:

```powershell
$trace = Invoke-RestMethod "http://127.0.0.1:8000/jobs/$($analyze.job_id)/trace"
$trace.trace.events | Select-Object step_name, agent_name, status, duration_ms, provider_used, model_used
$trace.metrics
$trace.ai_metadata
```

The agent trace is the audit trail for the job. It records the major agents that touched the migration, how long they ran, whether they succeeded or fell back, and which AI provider/model was used when relevant. Optimization metrics make the run measurable: scanned files, detected app surface area, generated files, manual work, coverage, parity, and runtime.

This is intentionally different from a simple AI prompt wrapper. The app first builds deterministic AppIR and typed plans, sends only compact migration context to AI providers, validates AI JSON through Pydantic schemas, records fallback behavior, then exposes trace and metrics for review.

View the MCP-ready internal tool registry:

```powershell
$tools = Invoke-RestMethod "http://127.0.0.1:8000/agents/tools"
$tools.tools | Select-Object name, category, risk_level, mcp_ready, requires_human_approval

$manifest = Invoke-RestMethod "http://127.0.0.1:8000/agents/mcp-manifest"
$manifest.mcp_server_implemented
$manifest.safety

$managerPlan = Invoke-RestMethod "http://127.0.0.1:8000/agents/execution-plan"
$managerPlan.steps | Select-Object order, step_name, tool_name, risk_level, requires_human_approval
```

MCP means Model Context Protocol: a standard way for AI agents to discover and call tools. PortPilot only exposes an MCP-ready manifest in this phase, not a full MCP server. That keeps the hackathon demo focused and safe while making the architecture ready for future external agent runtimes.

The registry turns repo ingestion, source analysis, UI analysis, planning, generation, verification, reporting, build verification, repair planning, and ZIP export into named tools with input/output schema hints and risk levels. `safe` tools are read-only or low-risk, `medium` tools write generated artifacts or exports, and `high` tools such as self-repair require human approval. This is what makes the platform agentic without becoming an uncontrolled prompt wrapper.

Screenshots make the run more auditable because they can reveal UI screens that source analysis missed. When screenshots indicate extra or conflicting screens, PortPilot adds risk and human-review items instead of pretending the migration is complete. Later OCR/vision upgrades can plug into `backend/app/ui/ocr_provider.py` without changing the API shape.

Check deterministic source analysis depth:

```powershell
$reports.reports.'app_ir.json'.view_models
$reports.reports.'app_ir.json'.repositories
$reports.reports.'app_ir.json'.use_cases
$reports.reports.'app_ir.json'.database_entities
$reports.reports.'app_ir.json'.state_management
$reports.reports.'app_ir.json'.business_logic_items
$reports.reports.'app_ir.json'.platform_risks
```

The analyzers stay lightweight for the MVP. Android, Flutter, and iOS extraction uses regex and file-structure signals to find screens, routes, API clients, models, state layers, persistence hints, business logic, and platform risks. This gives the planner better KMP candidates and safer human-review items without adding heavy AST parsers. A later AST upgrade can improve precision behind the same AppIR fields.

Expected report files in `$generate.output_dir`:

```text
app_ir.json
migration_plan.json
screenshot_ui_map.json
agent_trace.json
optimization_metrics.json
generated_repo_manifest.json
MIGRATION_REPORT.md
HUMAN_INTERVENTION_REPORT.md
PARITY_REPORT.json
```

Expected generated scaffold folders for Android to SwiftUI:

```text
generated\swiftui_app
generated\kmp_shared_module
```

### Public GitHub URL

Only public `github.com` repository URLs are supported for now. The backend runs:

```text
git clone --depth 1 https://github.com/owner/repo.git
```

It clones into:

```text
D:\Iport Ai\portpilot-ai\outputs\workspaces\{job_id}\source
```

Analyze a public GitHub repo:

```powershell
$githubBody = @{
  source_type = "github_url"
  source_location = "https://github.com/OWNER/REPO"
  screenshots = @()
  target = "ios_swiftui"
  notes = "GitHub demo workflow"
  force_refresh = $false
} | ConvertTo-Json

$githubAnalyze = Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/jobs/analyze" `
  -Method Post `
  -ContentType "application/json" `
  -Body $githubBody

$githubAnalyze.ingestion_method
$githubAnalyze.clone_status
$githubAnalyze.resolved_source_path
```

Plan:

```powershell
$githubActionBody = @{
  job_id = $githubAnalyze.job_id
  source_type = "github_url"
  source_location = "https://github.com/OWNER/REPO"
  screenshots = @()
  target = "ios_swiftui"
  notes = "GitHub demo workflow"
  force_refresh = $false
} | ConvertTo-Json

$githubPlan = Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/jobs/plan" `
  -Method Post `
  -ContentType "application/json" `
  -Body $githubActionBody

$githubPlan.ai_mode_used
$githubPlan.ai_status
```

Generate:

```powershell
$githubGenerate = Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/jobs/generate" `
  -Method Post `
  -ContentType "application/json" `
  -Body $githubActionBody

$githubGenerate.output_dir
```

Force a fresh clone for the same job by setting:

```powershell
force_refresh = $true
```

Invalid URLs such as non-`github.com` hosts, SSH URLs, URLs with embedded credentials, query strings, or fragments are rejected.

## 6. Automated checks

Backend tests:

```powershell
cd "D:\Iport Ai\portpilot-ai\backend"
python -m pytest
```

Frontend build:

```powershell
cd "D:\Iport Ai\portpilot-ai\frontend"
npm run build
```
