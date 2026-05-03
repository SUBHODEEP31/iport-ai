# iPort AI / PortPilot AI

iPort AI / PortPilot AI is a local-first migration intelligence platform for mobile apps. It accepts an Android, iOS, or Flutter repo path/ZIP plus screenshots, analyzes source structure, creates a normalized AppIR, plans a migration, generates a starter target repo scaffold, and produces reports for parity and human intervention.

It is not a fake universal one-click converter. It is closer to a serious migration workbench: deterministic extraction first, AI-planning-ready schemas second, generated scaffolds third, and honest reports throughout.

Pitch: PortPilot AI is an agentic mobile migration platform for normal Android/iOS/Flutter apps. It combines source analysis, vision-based UI understanding, KMP recommendation, native scaffold generation, build verification, self-repair, memory retrieval, and hallucination guarding.

## Why this is different

- Flutter keeps one codebase but does not automatically create native SwiftUI or Compose apps.
- KMP shares Kotlin business logic but does not migrate UI, permissions, or SDK setup by itself.
- General AI code generation often skips source inventory, parity reporting, and human-risk tracking.
- PortPilot centers the migration around AppIR, typed plans, generated manifests, and explicit manual work.

## Architecture

```text
Repo/ZIP/Screenshots
        |
        v
Repo Ingestor -> Source Detector
        |
        v
Deterministic Analyzers
 Android | iOS | Flutter | lightweight screenshot analysis
        |
        v
AppIR
        |
        v
Deterministic Migration Planner + KMP Advisor + Native Strategy Advisor
        |
        v
Optional AI Enhancement
 schema-validated MigrationPlan/KMPPlan/report/vision refinements
        |
        v
SwiftUI Generator | Kotlin/Compose Generator | KMP Generator
        |
        v
UI Parity Engine + Verifier + Quality Scorer + Hallucination Guard
        |
        v
Agent Trace + Optimization Metrics
        |
        v
Markdown/JSON Reports + Generated Repo Manifest
```

## MVP limits

Supported: login, onboarding, dashboard, tab navigation, list/detail, forms, profile/settings, API-driven screens, basic local storage, and simple validation/business rules.

Not claimed: perfect conversion, payment-heavy apps, camera-heavy apps, maps-heavy apps, AR/VR, complex background services, custom hardware integrations, pixel-perfect animations, or production release without human review.

## Setup

Backend:

```bash
cd portpilot-ai/backend
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
```

Frontend:

```bash
cd portpilot-ai/frontend
npm install
```

## Run

Backend:

```bash
cd portpilot-ai/backend
.venv\Scripts\activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend:

```bash
cd portpilot-ai/frontend
npm run dev
```

Open `http://localhost:3000`.

## Optional AI enhancement

The deterministic analyzer remains the base pipeline. AI mode is optional and only runs after AppIR and deterministic plans exist. PortPilot sends compact summaries from AppIR plus a capped set of relevant source-file excerpts, not the entire repo blindly.

Default mode is deterministic only:

```powershell
AI_MODE=off
```

Gemini can be used as the primary free/student cloud provider:

```env
AI_MODE=gemini
GEMINI_API_KEY=your-gemini-key
GEMINI_MODEL=gemini-2.5-flash
AI_MAX_CONTEXT_FILES=12
```

OpenRouter can be used as a single provider:

```env
AI_MODE=openrouter
OPENROUTER_API_KEY=your-openrouter-key
OPENROUTER_MODEL=openrouter/free
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_APP_NAME=PortPilot AI
AI_MAX_CONTEXT_FILES=12
```

Recommended free/student mode tries Gemini, then OpenRouter, then deterministic:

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

OpenAI remains optional and still works when selected:

```env
AI_MODE=openai
OPENAI_API_KEY=your-openai-key
OPENAI_MODEL=gpt-5.5
OPENAI_REASONING_EFFORT=medium
AI_MAX_CONTEXT_FILES=12
```

Install the OpenAI SDK when using AI mode:

```powershell
cd portpilot-ai/backend
.\.venv\Scripts\activate
pip install openai
```

Gemini and OpenRouter use HTTPS through the Python standard library, so no local model download or Ollama setup is required. If any provider key is missing, quota/rate limits occur, the network fails, invalid JSON is returned, or Pydantic validation fails, PortPilot safely falls back to the next provider or deterministic output. API keys are never returned in API responses, reports, frontend state, or safe error summaries.

Optional AI vision can be enabled for screenshots:

```env
ENABLE_AI_VISION=true
```

When enabled, PortPilot tries Gemini/OpenRouter vision using only the screenshot image and compact screenshot hints. If vision fails, missing images are provided, invalid JSON is returned, or keys are unavailable, it falls back to local Pillow/filename analysis and records limitations.

## API usage examples

Health:

```bash
curl http://127.0.0.1:8000/health
```

Generate from a local Android sample:

```bash
curl -X POST http://127.0.0.1:8000/jobs/generate ^
  -H "Content-Type: application/json" ^
  -d "{\"source_type\":\"local_path\",\"source_location\":\"D:\\\\Iport Ai\\\\portpilot-ai\\\\samples\\\\android_basic_app\",\"screenshots\":[\"login.png\"],\"target\":\"ios_swiftui\",\"notes\":\"sample run\"}"
```

Fetch reports:

```bash
curl http://127.0.0.1:8000/jobs/{job_id}/reports
```

Preview generated artifacts:

```bash
curl http://127.0.0.1:8000/jobs/{job_id}/generated-tree
curl "http://127.0.0.1:8000/jobs/{job_id}/generated-file?path=generated/swiftui_app/ContentView.swift"
```

Download the generated output ZIP:

```bash
curl -L -o portpilot-output.zip http://127.0.0.1:8000/jobs/{job_id}/download
```

## Sample migration flow

1. Submit a local Android, iOS, or Flutter path.
2. Source detector classifies the repo.
3. Deterministic analyzer extracts screens, dependencies, models, APIs, permissions, assets, and platform features.
4. Pipeline writes `app_ir.json`.
5. Deterministic planner creates `migration_plan.json`.
6. Optional AI enhancement may refine the validated plan; invalid AI output is ignored.
7. Generator creates SwiftUI, Kotlin/Compose, or KMP scaffold under `outputs/{job_id}/generated`.
8. Verifier writes parity and human-intervention reports.
9. Optional AI report enhancer may rewrite markdown reports; failures keep deterministic reports.
10. Agent trace and optimization metrics are saved for auditability and demo review.
11. Quality score, UI parity estimate, memory retrieval, and hallucination guard artifacts are saved.
12. Generated scaffolds, reports, and JSON artifacts can be previewed in the UI or downloaded as a ZIP.

## Final MVP capabilities

- Vision/OCR screen understanding: `screenshot_vision_map.json`
- UI parity estimate and screen blueprints: `UI_PARITY_REPORT.json`, `screen_blueprints.json`
- Quality score: `quality_score.json`
- Hallucination guard: `hallucination_guard_report.json`
- Memory/RAG retrieval: `memory_patterns_used.json`, local patterns in `outputs/memory/migration_patterns.json`
- Preview-ready SwiftUI: `AppTheme.swift`, reusable components, `PreviewData.swift`, `#Preview` blocks, and `PREVIEW_GUIDE.md`
- Kotlin/Compose previews and `Theme.kt`
- Safe generated-file self-repair for structural issues

These are estimates and scaffolds for normal apps. PortPilot separates generated, approximated, stubbed, and manual-required work in reports.

## Agent trace and metrics

Every job writes:

```text
agent_trace.json
optimization_metrics.json
```

The trace records each major agent step: repo ingestion, source detection, source analysis, screenshot analysis, deterministic planning, AI planning, KMP advice, target generation, verification, and report generation. Each event includes status, duration, compact input/output summaries, safe error summaries, provider used, and model used.

Metrics make the migration measurable: files scanned, screens/models/endpoints/dependencies detected, KMP candidates, generated files, unsupported features, manual review items, coverage scores, parity score, and total runtime.

Fetch the audit payload:

```bash
curl http://127.0.0.1:8000/jobs/{job_id}/trace
```

This is the main difference from a simple AI prompt wrapper: PortPilot shows the deterministic evidence, schema-validated AI stages, fallbacks, generated artifacts, and coverage numbers that led to the result. API keys are never included in trace, metrics, reports, or frontend responses.

## MCP-ready internal tool registry

PortPilot now describes its internal capabilities as structured tools. MCP means Model Context Protocol: a standard way for AI systems to discover tools, understand their inputs/outputs, and call them safely. PortPilot does not run a full MCP server yet; it exposes an MCP-ready manifest for documentation, demos, and future integration.

Current internal tools include repo ingestion, source detection, Android/Flutter/iOS analysis, UI analysis, migration planning, KMP recommendations, SwiftUI/Kotlin/KMP generation, reports, structural verification, build verification, self-repair planning, and ZIP export.

Fetch the registry:

```bash
curl http://127.0.0.1:8000/agents/tools
curl http://127.0.0.1:8000/agents/mcp-manifest
curl http://127.0.0.1:8000/agents/execution-plan
```

Each tool has typed input/output schema hints, a risk level (`safe`, `medium`, or `high`), an approval requirement, a callable path, and an MCP-ready flag. This maps PortPilot’s agentic flow to named operations instead of one giant prompt. The Manager Agent can explain the future execution plan, while today’s production pipeline remains deterministic and unchanged.

## Screenshot analysis

Screenshots improve migration planning by adding UI evidence that may not be obvious from source files alone, especially for login, form, list, onboarding, profile, settings, and home/dashboard screens.

In the MVP, screenshot analysis is intentionally lightweight and local:

- If Pillow is installed, PortPilot reads image dimensions, aspect ratio, orientation, dominant colors, and simple visual hints.
- If Pillow is unavailable or an image cannot be opened, it falls back to filename/path metadata.
- OCR is abstracted behind a no-op provider today, so no paid OCR, cloud vision API, or heavy local OCR dependency is required.
- Screenshot maps are saved to `screenshot_ui_map.json` and summarized in `MIGRATION_REPORT.md`.

Future upgrades can add Tesseract, EasyOCR, or a cloud OCR/vision provider behind the same OCR interface without changing the migration planner contract.

## Deterministic source analysis depth

PortPilot uses lightweight repo parsing before any AI step. The MVP intentionally avoids heavy AST frameworks, but it now extracts useful migration structure with careful regex and file-structure analysis:

- Android: Compose screens, navigation routes, Retrofit endpoints, data classes, Room entities/DAOs/databases, ViewModels, repositories, use cases, validation/business logic hints, and platform risks such as Firebase, maps, camera, and notifications.
- Flutter: StatelessWidget/StatefulWidget screens, MaterialApp and Navigator routes, common widgets, models, HTTP/Dio usage, state-management hints such as provider/bloc/riverpod/getx, business logic functions, and plugin risks.
- iOS: SwiftUI View structs, navigation/list/form/tab UI hints, Codable models, URLSession usage, ObservableObject/ViewModel classes, business logic functions, and platform features such as camera, location, notifications, HealthKit, maps, and keychain.

This strengthens migration quality because the planner can identify shared KMP candidates, source architecture layers, risky native integrations, and business rules that need unit tests before generated UI is trusted. A future AST parser can replace or augment these heuristics without changing the AppIR contract.

## Generated repo preview and ZIP

After generation, the UI shows a generated file tree, safe text-file preview, and a ZIP download button. The ZIP contains generated app scaffolds plus report artifacts such as `app_ir.json`, `migration_plan.json`, `agent_trace.json`, `optimization_metrics.json`, and `generated_repo_manifest.json`.

The download intentionally excludes source workspaces, cloned source repos, `.env` files, and secret-looking files. Open generated SwiftUI files in Xcode by inspecting `generated/swiftui_app`, Android/Kotlin files in Android Studio from `generated/kotlin_compose_app`, and KMP shared logic from `generated/kmp_shared_module`. Final platform build and testing still require Xcode or Android Studio.

## Build verification

PortPilot runs safe build verification after generation when `ENABLE_BUILD_VERIFICATION=true` (default). Verification is structural by default: it checks generated SwiftUI, Kotlin/Compose, and KMP files without running arbitrary commands.

On Windows or Linux, real iOS verification is skipped with a clear message: macOS + Xcode are required. On macOS, set:

```env
ENABLE_XCODE_VERIFICATION=true
```

to allow a safe `xcodebuild`/`swift build` attempt from inside the generated SwiftUI output folder. Android/KMP command builds are disabled by default. To allow generated Gradle wrapper checks only:

```env
ENABLE_BUILD_COMMANDS=true
```

Self-repair is disabled by default:

```env
ENABLE_SELF_REPAIR=true
MAX_REPAIR_ATTEMPTS=2
```

The MVP self-repair architecture records repair reports and eligible generated files, but avoids broad risky edits. It never edits cloned source workspaces and can only target safe generated text files.

Deployment note: Linux/Windows backends cannot run real iOS builds. Production iOS verification needs a Mac worker, such as a Mac mini, a lab Mac, GitHub Actions macOS, Mac cloud, or another trusted macOS runner. `MAC_WORKER_MODE=remote` is a safe placeholder for that future architecture and does not send secrets.

## Roadmap

- Phase 1: Android to SwiftUI + KMP advisor
- Phase 2: Flutter to native
- Phase 3: iOS to Android
- Phase 4: build verification on Mac/Xcode
- Phase 5: dataset collection + fine-tuning
