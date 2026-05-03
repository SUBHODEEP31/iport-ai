from typing import Literal

from pydantic import BaseModel, Field


RiskLevel = Literal["safe", "medium", "high"]

REQUIRED_TOOL_NAMES = [
    "repo.ingest",
    "source.detect",
    "android.analyze",
    "flutter.analyze",
    "ios.analyze",
    "ui.analyze",
    "migration.plan",
    "kmp.recommend",
    "swiftui.generate",
    "kotlin.generate",
    "kmp.generate",
    "reports.generate",
    "verifier.run",
    "build.verify",
    "self_repair.plan",
    "zip.export",
]


class ToolDefinition(BaseModel):
    name: str
    description: str
    category: str
    input_schema: dict = Field(default_factory=dict)
    output_schema: dict = Field(default_factory=dict)
    risk_level: RiskLevel = "safe"
    requires_human_approval: bool = False
    callable_path: str
    mcp_ready: bool = True
    enabled: bool = True


class ToolRegistry:
    def __init__(self, tools: list[ToolDefinition] | None = None):
        self._tools = tools or registered_tools()

    def all_tools(self) -> list[ToolDefinition]:
        return list(self._tools)

    def enabled_tools(self) -> list[ToolDefinition]:
        return [tool for tool in self._tools if tool.enabled]

    def get(self, name: str) -> ToolDefinition | None:
        return next((tool for tool in self._tools if tool.name == name), None)

    def as_safe_payload(self) -> dict:
        return {"tools": [tool.model_dump(mode="json") for tool in self._tools]}


def registered_tools() -> list[ToolDefinition]:
    return [
        ToolDefinition(
            name="repo.ingest",
            description="Prepare a local, ZIP, or GitHub source repository inside the job workspace.",
            category="ingestion",
            input_schema={"source_type": "github_url|zip_path|local_path", "source_location": "string", "force_refresh": "boolean"},
            output_schema={"source_path": "string", "ingestion_method": "string"},
            risk_level="medium",
            callable_path="app.analyzers.repo_ingestor.ingest_repo_with_metadata",
        ),
        ToolDefinition(
            name="source.detect",
            description="Detect whether the source repo is Android, Flutter, iOS, or unknown.",
            category="analysis",
            input_schema={"source_path": "string"},
            output_schema={"detected_source_type": "android|flutter|ios|unknown"},
            callable_path="app.analyzers.source_detector.detect_source_type",
        ),
        ToolDefinition(
            name="android.analyze",
            description="Extract Android screens, models, APIs, platform risks, and business logic hints.",
            category="analysis",
            input_schema={"source_path": "string"},
            output_schema={"app_ir": "AppIR"},
            callable_path="app.analyzers.android_analyzer.analyze_android_repo",
        ),
        ToolDefinition(
            name="flutter.analyze",
            description="Extract Flutter widgets, routes, models, API usage, state management, and plugin risks.",
            category="analysis",
            input_schema={"source_path": "string"},
            output_schema={"app_ir": "AppIR"},
            callable_path="app.analyzers.flutter_analyzer.analyze_flutter_repo",
        ),
        ToolDefinition(
            name="ios.analyze",
            description="Extract SwiftUI views, Codable models, navigation, URLSession usage, and iOS platform risks.",
            category="analysis",
            input_schema={"source_path": "string"},
            output_schema={"app_ir": "AppIR"},
            callable_path="app.analyzers.ios_analyzer.analyze_ios_repo",
        ),
        ToolDefinition(
            name="ui.analyze",
            description="Extract lightweight screenshot dimensions, orientation, colors, inferred screen type, and UI components.",
            category="analysis",
            input_schema={"screenshots": "string[]"},
            output_schema={"ui_maps": "ScreenshotUIMap[]"},
            callable_path="app.ui.screenshot_analyzer.analyze_screenshots",
        ),
        ToolDefinition(
            name="migration.plan",
            description="Create a deterministic migration plan from AppIR and screenshot maps.",
            category="planning",
            input_schema={"app_ir": "AppIR", "target": "MigrationTarget", "ui_maps": "ScreenshotUIMap[]"},
            output_schema={"migration_plan": "MigrationPlan"},
            callable_path="app.planners.migration_planner.create_migration_plan",
        ),
        ToolDefinition(
            name="kmp.recommend",
            description="Recommend KMP shared logic candidates and native boundaries.",
            category="planning",
            input_schema={"app_ir": "AppIR"},
            output_schema={"kmp_plan": "KMPPlan"},
            callable_path="app.planners.kmp_advisor.advise_kmp",
        ),
        ToolDefinition(
            name="swiftui.generate",
            description="Generate a SwiftUI scaffold from AppIR.",
            category="generation",
            input_schema={"app_ir": "AppIR", "output_dir": "string"},
            output_schema={"manifest": "GeneratedRepoManifest"},
            risk_level="medium",
            callable_path="app.generators.swiftui_generator.generate_swiftui_app",
        ),
        ToolDefinition(
            name="kotlin.generate",
            description="Generate an Android Kotlin/Compose scaffold from AppIR.",
            category="generation",
            input_schema={"app_ir": "AppIR", "output_dir": "string"},
            output_schema={"manifest": "GeneratedRepoManifest"},
            risk_level="medium",
            callable_path="app.generators.kotlin_compose_generator.generate_kotlin_compose_app",
        ),
        ToolDefinition(
            name="kmp.generate",
            description="Generate a Kotlin Multiplatform shared module scaffold.",
            category="generation",
            input_schema={"app_ir": "AppIR", "output_dir": "string"},
            output_schema={"manifest": "GeneratedRepoManifest"},
            risk_level="medium",
            callable_path="app.generators.kmp_generator.generate_kmp_scaffold",
        ),
        ToolDefinition(
            name="reports.generate",
            description="Write Markdown and JSON migration, parity, intervention, trace, and metrics reports.",
            category="reporting",
            input_schema={"app_ir": "AppIR", "migration_plan": "MigrationPlan", "parity": "ParityReport"},
            output_schema={"report_paths": "string[]"},
            callable_path="app.generators.report_generator.write_pipeline_reports",
        ),
        ToolDefinition(
            name="verifier.run",
            description="Run structural parity and generated-repo checks.",
            category="verification",
            input_schema={"output_dir": "string", "app_ir": "AppIR", "migration_plan": "MigrationPlan"},
            output_schema={"issues": "string[]"},
            callable_path="app.verifier.structure_verifier.verify_generated_structure",
        ),
        ToolDefinition(
            name="build.verify",
            description="Run safe generated-output build verification with structural checks and gated command builds.",
            category="verification",
            input_schema={"job_id": "string", "output_dir": "string", "settings": "Settings"},
            output_schema={"build_report": "BuildVerificationReport"},
            risk_level="medium",
            callable_path="app.verifier.build_verifier.verify_generated_outputs",
        ),
        ToolDefinition(
            name="self_repair.plan",
            description="Plan safe generated-file-only self-repair after build verification errors.",
            category="repair",
            input_schema={"job_id": "string", "generated_dir": "string", "build_report": "BuildVerificationReport"},
            output_schema={"repair_report": "RepairReport"},
            risk_level="high",
            requires_human_approval=True,
            callable_path="app.verifier.self_repair.attempt_self_repair",
        ),
        ToolDefinition(
            name="zip.export",
            description="Export generated scaffolds and safe report artifacts as a ZIP.",
            category="export",
            input_schema={"job_id": "string"},
            output_schema={"zip": "application/zip"},
            risk_level="medium",
            callable_path="app.api.routes_jobs.download_generated_output",
        ),
    ]


def get_tool_registry() -> ToolRegistry:
    return ToolRegistry()


def tool_by_name(name: str) -> ToolDefinition | None:
    return get_tool_registry().get(name)
