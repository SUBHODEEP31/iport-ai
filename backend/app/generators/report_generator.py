from pathlib import Path

from app.agents.manager_agent import ManagerAgent
from app.agents.tool_registry import get_tool_registry
from app.schemas.app_ir import AppIR, ScreenRole
from app.schemas.migration_plan import MigrationPlan
from app.schemas.reports import GeneratedRepoManifest, HumanInterventionItem, HumanInterventionReport, ParityReport
from app.schemas.ui_map import ScreenshotUIMap
from app.services.filesystem import write_json, write_text


def write_pipeline_reports(
    output_dir: Path,
    app_ir: AppIR,
    plan: MigrationPlan,
    manifests: list[GeneratedRepoManifest],
    parity: ParityReport,
    ui_maps: list[ScreenshotUIMap] | None = None,
) -> None:
    write_json(output_dir / "app_ir.json", app_ir)
    write_json(output_dir / "migration_plan.json", plan)
    write_json(output_dir / "PARITY_REPORT.json", parity)
    write_json(output_dir / "screenshot_ui_map.json", {"screenshots": [ui_map.model_dump(mode="json") for ui_map in (ui_maps or [])]})
    write_json(output_dir / "generated_repo_manifest.json", _merge_manifests(manifests))
    write_json(
        output_dir / "HUMAN_INTERVENTION_REPORT.json",
        HumanInterventionReport(
            items=plan.human_intervention_items,
            detailed_items=_detailed_human_items(app_ir, plan, manifests, ui_maps or []),
            unsupported_features=plan.unsupported_features,
            notes=[
                "Generated code is a scaffold for migration review, not an App Store or Play Store ready app.",
                "Every manual item should be resolved by an engineer before production release.",
            ],
        ),
    )
    write_text(output_dir / "MIGRATION_REPORT.md", _migration_markdown(app_ir, plan, parity, manifests, ui_maps or []))
    write_text(output_dir / "HUMAN_INTERVENTION_REPORT.md", _human_markdown(app_ir, plan, manifests, ui_maps or []))
    if plan.target_type in {"kmp_helper_only", "kmp_helper", "hybrid_swiftui_kmp"}:
        write_json(output_dir / "kmp_file_map.json", _kmp_file_map(app_ir, plan))
        write_json(output_dir / "kmp_refactor_plan.json", _kmp_refactor_plan(app_ir, plan))
        write_text(output_dir / "KMP_RECOMMENDATION_REPORT.md", _kmp_recommendation_markdown(app_ir, plan))


def _merge_manifests(manifests: list[GeneratedRepoManifest]) -> dict:
    return {
        "generators": [manifest.generator for manifest in manifests],
        "target_types": [manifest.target_type for manifest in manifests],
        "files": [file.model_dump(mode="json") for manifest in manifests for file in manifest.files],
    }


def _migration_markdown(
    app_ir: AppIR,
    plan: MigrationPlan,
    parity: ParityReport,
    manifests: list[GeneratedRepoManifest],
    ui_maps: list[ScreenshotUIMap],
) -> str:
    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    ignored_screens = [screen for screen in app_ir.screens if screen.role != ScreenRole.screen]
    screens = "\n".join(f"- {screen.name} ({screen.type}, route: {screen.route or 'none'})" for screen in real_screens) or "- No confident screens detected."
    endpoints = "\n".join(f"- {endpoint.method} {endpoint.path}" for endpoint in app_ir.api_endpoints) or "- No endpoints detected."
    files = "\n".join(f"- {file.path}" for manifest in manifests for file in manifest.files) or "- No generated files."
    rationale = "\n".join(f"- {item}" for item in plan.rationale)
    screenshot_analysis = _screenshot_markdown(ui_maps)
    business_logic = _business_logic_markdown(app_ir)
    output_artifacts = _output_artifacts_markdown(manifests)
    preview_readiness = swiftui_preview_readiness_markdown(manifests)
    agent_tooling = agent_tooling_markdown()
    return f"""# Migration Report

## Summary

- App: {app_ir.app_name}
- Source: {app_ir.detected_source_type}
- Target: {plan.target_type}
- Strategy: {plan.recommended_strategy}
- Confidence: {plan.confidence_score:.2f}

## Rationale

{rationale}

## What Was Completed

{_completed_markdown(app_ir, plan, manifests)}

## What Was Not Completed

{_not_completed_markdown(plan, manifests)}

## KMP Recommendation

{_kmp_summary_markdown(plan)}

## Detected Screens

{screens}

## Real Screens Generated

{_real_screens_markdown(real_screens, manifests)}

## Components/Helpers Ignored

{_ignored_components_markdown(ignored_screens)}

## API Endpoints

{endpoints}

## Business Logic Extraction

{business_logic}

## Screenshot/UI Analysis

{screenshot_analysis}

## Template-Based UI Generation

{_template_generation_markdown(ui_maps)}

## Mock Data Used

{_mock_data_markdown(app_ir, manifests)}

## Behavior Preservation

{_behavior_preservation_markdown(app_ir, manifests)}

## Generated Files

{files}

## SwiftUI Source Evidence

{_swiftui_source_evidence_markdown(app_ir, manifests)}

## Source Evidence File References

{_source_evidence_file_references(app_ir)}

## Confidence Per Screen

{_screen_confidence_markdown(app_ir, ui_maps)}

## Mock Backend First

{_mock_backend_first_markdown(manifests)}

## Risks

{_risks_markdown(app_ir, plan)}

## Next Repair Steps

{_next_repair_steps_markdown(app_ir, plan, manifests, ui_maps)}

## Output Artifacts

{output_artifacts}

## SwiftUI Preview Readiness

{preview_readiness}

## Agent Tooling Summary

{agent_tooling}

## Parity Snapshot

- Screen coverage: {parity.screen_coverage:.2f}
- Model coverage: {parity.model_coverage:.2f}
- API stub coverage: {parity.api_stub_coverage:.2f}
- Navigation coverage: {parity.navigation_coverage:.2f}
- Manual risk score: {parity.manual_risk_score:.2f}

This report is intentionally conservative. Generated output must be reviewed by humans before production use.

## Remaining Manual Work

{_remaining_manual_work_markdown(plan)}
"""


def _screenshot_markdown(ui_maps: list[ScreenshotUIMap]) -> str:
    if not ui_maps:
        return "- No screenshots were provided for lightweight visual analysis.\n- Visual analysis is lightweight in MVP; OCR can be enabled later."
    lines = ["Visual analysis is lightweight in MVP; OCR can be enabled later."]
    for ui_map in ui_maps:
        dims = f"{ui_map.width}x{ui_map.height}" if ui_map.width and ui_map.height else "unknown dimensions"
        components = ", ".join(component.type.value for component in ui_map.inferred_components) or "unknown components"
        colors = ", ".join(ui_map.dominant_colors[:3]) or "no dominant colors"
        lines.append(
            f"- {ui_map.screenshot_path}: {dims}, {ui_map.orientation}, "
            f"inferred {ui_map.inferred_screen_type}, confidence {ui_map.confidence:.2f}, "
            f"components: {components}, colors: {colors}."
        )
    return "\n".join(lines)


def _real_screens_markdown(real_screens, manifests: list[GeneratedRepoManifest]) -> str:
    generated_paths = " ".join(file.path.replace("\\", "/") for manifest in manifests for file in manifest.files)
    lines = []
    for screen in real_screens:
        status = "generated" if f"/Screens/{screen.name}.swift" in generated_paths or f"\\Screens\\{screen.name}.swift" in generated_paths else "not generated"
        lines.append(f"- {screen.name}: {status}; role=screen; route={screen.route or 'none'}.")
    return "\n".join(lines) or "- No role=screen composables were generated."


def _ignored_components_markdown(ignored_screens) -> str:
    if not ignored_screens:
        return "- No preview/helper composables were detected."
    lines = []
    for screen in ignored_screens[:20]:
        lines.append(f"- {screen.name}: role={screen.role.value}; source={', '.join(screen.source_files) or 'unknown'}.")
    if len(ignored_screens) > 20:
        lines.append(f"- {len(ignored_screens) - 20} additional helper/component composables omitted from main screen generation.")
    return "\n".join(lines)


def _template_generation_markdown(ui_maps: list[ScreenshotUIMap]) -> str:
    if not ui_maps:
        return "\n".join(
            [
                "- No screenshot evidence was available, so SwiftUI layout uses source-type templates and AppIR roles.",
                "- UI parity should be treated as a source-code-based UI approximation and is capped in `UI_PARITY_REPORT.json`.",
            ]
        )
    return "- Screenshot/UI evidence was available; generated layout uses screenshot-informed blueprints where matched."


def _mock_data_markdown(app_ir: AppIR, manifests: list[GeneratedRepoManifest]) -> str:
    generated_paths = " ".join(file.path.replace("\\", "/") for manifest in manifests for file in manifest.files)
    lines = ["- `PreviewData.swift` provides deterministic preview/mock fixtures."]
    repository_files = sorted({Path(path).name for path in generated_paths.split() if path.endswith("Repository.swift")})
    if repository_files:
        lines.append("- Generated Swift repositories use in-memory sample state for offline preview: " + ", ".join(repository_files) + ".")
    if not app_ir.api_endpoints:
        lines.append("- No API endpoints were detected, so no active Swift `APIService.swift` was generated.")
    return "\n".join(lines)


def _behavior_preservation_markdown(app_ir: AppIR, manifests: list[GeneratedRepoManifest]) -> str:
    generated_paths = " ".join(file.path.replace("\\", "/") for manifest in manifests for file in manifest.files)
    preserved: list[str] = []
    stubbed: list[str] = []
    view_model_files = sorted({Path(path).name for path in generated_paths.split() if "/ViewModels/" in path.replace("\\", "/")})
    repository_files = sorted({Path(path).name for path in generated_paths.split() if "/Repositories/" in path.replace("\\", "/")})
    if view_model_files:
        preserved.append("ViewModel/state intent via generated ObservableObject files: " + ", ".join(view_model_files[:6]) + ".")
    if repository_files:
        stubbed.append("Persistence/data access is generated as source-backed mock or interface state; production storage wiring remains manual.")
    if app_ir.api_endpoints and "APIService.swift" in generated_paths:
        stubbed.append("Network methods are evidence-backed stubs and require base URL/auth/decoding implementation.")
    if not preserved:
        preserved.append("Source-grounded UI structure is preserved where Compose tree evidence was extracted.")
    return "\n".join(["Preserved:"] + [f"- {item}" for item in preserved] + ["", "Stubbed:"] + [f"- {item}" for item in (stubbed or ["No behavior stubs recorded."])])


def _swiftui_source_evidence_markdown(app_ir: AppIR, manifests: list[GeneratedRepoManifest]) -> str:
    screen_sources = {screen.name: screen.source_files for screen in app_ir.screens}
    model_sources = {model.name: model.source_files for model in app_ir.models}
    lines: list[str] = []
    for manifest in manifests:
        if manifest.target_type != "ios_swiftui":
            continue
        for file in manifest.files:
            normalized = file.path.replace("\\", "/")
            name = Path(normalized).stem
            sources: list[str] = []
            if "/Screens/" in normalized:
                sources = screen_sources.get(name, [])
            elif "/Models/" in normalized:
                sources = model_sources.get(name, [])
            elif "/ViewModels/" in normalized or "/Repositories/" in normalized:
                sources = sorted({source for values in screen_sources.values() for source in values})
            if sources:
                lines.append(f"- {Path(normalized).name}: {', '.join(sources)}")
    return "\n".join(lines) or "- No SwiftUI source evidence mapping recorded."


def _source_evidence_file_references(app_ir: AppIR) -> str:
    files = sorted(
        {
            source
            for screen in app_ir.screens
            for source in screen.source_files
        }
        | {
            source
            for model in app_ir.models
            for source in model.source_files
        }
        | {
            endpoint.source_file
            for endpoint in app_ir.api_endpoints
            if endpoint.source_file
        }
    )
    if not files:
        return "- No source file references were recorded."
    return "\n".join(f"- `{path}`" for path in files[:80])


def _screen_confidence_markdown(app_ir: AppIR, ui_maps: list[ScreenshotUIMap]) -> str:
    screenshot_names = {Path(item.screenshot_path).stem.lower() for item in ui_maps}
    lines: list[str] = []
    for screen in [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]:
        score = 0.48
        reasons = []
        if screen.source_files:
            score += 0.18
            reasons.append("source files")
        if screen.route:
            score += 0.1
            reasons.append("navigation")
        if screen.ui_components:
            score += 0.08
            reasons.append("UI components")
        if any(screen.name.lower().removesuffix("view").removesuffix("screen") in name for name in screenshot_names):
            score += 0.12
            reasons.append("screenshot")
        lines.append(f"- {screen.name}: {min(score, 0.9):.2f} ({', '.join(reasons) or 'name heuristic'}).")
    return "\n".join(lines) or "- No screens were detected."


def _mock_backend_first_markdown(manifests: list[GeneratedRepoManifest]) -> str:
    paths = [file.path.replace("\\", "/") for manifest in manifests for file in manifest.files]
    mock_files = [Path(path).name for path in paths if "/Services/Mock" in path or "/MockData/" in path]
    if not mock_files:
        return "- No mock service files were generated for this target."
    return "\n".join(
        [
            "- Generated app uses local mock services before production backend SDK wiring.",
            "- Mock files: " + ", ".join(sorted(set(mock_files))) + ".",
            "- Firebase, Firestore, Storage, and OTP setup are documented separately and require a real iOS Firebase app configuration.",
        ]
    )


def _risks_markdown(app_ir: AppIR, plan: MigrationPlan) -> str:
    risks = app_ir.platform_risks + app_ir.risk_items + plan.unsupported_features
    return "\n".join(f"- {item}" for item in dict.fromkeys(risks)) or "- No deterministic risks recorded, but manual production review is still required."


def _next_repair_steps_markdown(app_ir: AppIR, plan: MigrationPlan, manifests: list[GeneratedRepoManifest], ui_maps: list[ScreenshotUIMap]) -> str:
    steps = [
        "Run the generated Swift project on macOS with Xcode and keep the status as PREVIEW_ONLY until a real build passes.",
        "Review `conversion_mapping.json` and confirm every critical Android screen has a SwiftUI owner.",
    ]
    if not ui_maps:
        steps.append("Add source screenshots or confirm README screenshot resolution for visual parity work.")
    if "firebase" in " ".join(app_ir.platform_features).lower() or app_ir.auth:
        steps.append("Configure iOS Firebase and replace mock services after `GoogleService-Info.plist` is available.")
    if plan.human_intervention_items:
        steps.extend(plan.human_intervention_items[:5])
    return "\n".join(f"- {step}" for step in steps)


def _remaining_manual_work_markdown(plan: MigrationPlan) -> str:
    return "\n".join(f"- {item}" for item in plan.human_intervention_items) or "- Production review is still required even though no specific manual items were detected."


def _business_logic_markdown(app_ir: AppIR) -> str:
    lines: list[str] = []
    if app_ir.business_logic_items:
        lines.append("Detected rules/functions:")
        lines.extend(f"- {item}" for item in app_ir.business_logic_items)
    else:
        lines.append("- No deterministic business logic functions or validation rules detected.")

    kmp_items = [item for item in app_ir.kmp_candidates if item.startswith(("usecase:", "repository:", "business:", "model:", "network:"))]
    if kmp_items:
        lines.append("")
        lines.append("Recommended KMP/shared logic candidates:")
        lines.extend(f"- {item}" for item in kmp_items)

    risks = app_ir.platform_risks or [item for item in app_ir.risk_items if "platform" in item.lower()]
    if risks:
        lines.append("")
        lines.append("Risky platform-specific logic:")
        lines.extend(f"- {item}" for item in risks)
    return "\n".join(lines)


def _output_artifacts_markdown(manifests: list[GeneratedRepoManifest]) -> str:
    generators = {manifest.generator for manifest in manifests}
    lines = ["Generated output is a scaffold for engineering review."]
    if "swiftui" in " ".join(generators).lower() or any(manifest.target_type == "ios_swiftui" for manifest in manifests):
        lines.append("- SwiftUI app scaffold: open `generated/swiftui_app` in Xcode or copy files into an iOS app target.")
    if any(manifest.target_type == "android_kotlin" for manifest in manifests):
        lines.append("- Kotlin app scaffold: open `generated/kotlin_compose_app` in Android Studio.")
    if any("kmp" in manifest.generator.lower() or manifest.target_type == "kmp_helper" for manifest in manifests):
        lines.append("- KMP shared module: inspect `generated/kmp_shared_module`, especially `shared/src/commonMain/kotlin`.")
    lines.append("- Reports and machine-readable artifacts are included beside the generated folder.")
    lines.append("- Final platform build and testing still require Xcode and/or Android Studio; PortPilot has not run build verification.")
    return "\n".join(lines)


def swiftui_preview_readiness_markdown(manifests: list[GeneratedRepoManifest] | None = None) -> str:
    swiftui_files = [
        file.path
        for manifest in (manifests or [])
        if manifest.target_type == "ios_swiftui"
        for file in manifest.files
        if file.path.endswith(".swift")
    ]
    if not swiftui_files:
        return "- SwiftUI output was not generated for this target."
    preview_files = [path for path in swiftui_files if "ContentView.swift" in path or "/Screens/" in path.replace("\\", "/") or "/Views/" in path.replace("\\", "/")]
    return "\n".join(
        [
            "- Generated SwiftUI screens include `#Preview` blocks for Xcode Canvas review.",
            "- `PreviewData.swift` provides mock items, profile data, and fixture strings for previews.",
            "- `PREVIEW_GUIDE.md` explains how to open the scaffold, enable Canvas, use `#Preview`, and run the app in an iPhone Simulator.",
            f"- Preview-ready SwiftUI files expected: {len(preview_files)}.",
        ]
    )


def agent_tooling_markdown() -> str:
    registry = get_tool_registry()
    tools = registry.all_tools()
    plan = ManagerAgent().execution_plan()
    tool_lines = "\n".join(
        f"- `{tool.name}` ({tool.category}, risk: {tool.risk_level}, MCP-ready: {str(tool.mcp_ready).lower()})"
        for tool in tools
    )
    plan_lines = "\n".join(f"- {step.order}. {step.step_name}: `{step.tool_name}`" for step in plan.steps)
    return "\n".join(
        [
            f"PortPilot exposes {len(tools)} internal tools through an MCP-ready registry. This is documentation and structured discovery, not a full MCP server yet.",
            "",
            "MCP-ready tool list:",
            tool_lines or "- No tools registered.",
            "",
            "Manager Agent execution plan:",
            plan_lines or "- No execution plan available.",
            "",
            "This is more than a prompt wrapper because each step is a named tool with typed inputs, typed outputs, risk metadata, approval metadata, generated artifacts, trace events, and reportable metrics.",
        ]
    )


def _human_markdown(app_ir: AppIR, plan: MigrationPlan, manifests: list[GeneratedRepoManifest], ui_maps: list[ScreenshotUIMap]) -> str:
    detailed = _detailed_human_items(app_ir, plan, manifests, ui_maps)
    grouped = _group_human_items(detailed)
    unsupported = "\n".join(f"- {item}" for item in plan.unsupported_features) or "- None detected."
    return f"""# Human Intervention Report

## Required Review

{grouped}

## Unsupported Or Risky Features

{unsupported}

## Production Note

iPort AI / PortPilot AI never claims exact production parity. Treat generated code as a structured migration scaffold.
"""


def _completed_markdown(app_ir: AppIR, plan: MigrationPlan, manifests: list[GeneratedRepoManifest]) -> str:
    files = [file.path for manifest in manifests for file in manifest.files]
    lines = []
    if any("swiftui_app" in path.replace("\\", "/") for path in files):
        lines.append("- SwiftUI app scaffold generated from detected source screens/models.")
    if any("kotlin_compose_app" in path.replace("\\", "/") for path in files):
        lines.append("- Kotlin Compose app scaffold generated.")
    if any("kmp_shared_module" in path.replace("\\", "/") for path in files):
        lines.append("- KMP shared module scaffold generated because hybrid mode was selected.")
    if plan.target_type in {"kmp_helper_only", "kmp_helper"}:
        lines.append("- KMP advisory artifacts generated; no converted app scaffold was produced.")
    if app_ir.models:
        lines.append(f"- Parsed {len(app_ir.models)} data model(s).")
    if app_ir.api_endpoints:
        lines.append(f"- Detected {len(app_ir.api_endpoints)} API endpoint(s).")
    return "\n".join(lines) or "- Analysis completed; no generated app files were required for this mode."


def _not_completed_markdown(plan: MigrationPlan, manifests: list[GeneratedRepoManifest]) -> str:
    lines = []
    generated_paths = " ".join(file.path.replace("\\", "/") for manifest in manifests for file in manifest.files)
    if plan.target_type in {"android_to_swiftui", "ios_swiftui"} and "kmp_shared_module" not in generated_paths:
        lines.append("- KMP module was not generated because this is SwiftUI app migration mode. KMP is optional.")
    if plan.human_intervention_items:
        lines.extend(f"- {item}" for item in plan.human_intervention_items[:8])
    return "\n".join(lines) or "- No additional incomplete items were detected beyond production review."


def _kmp_summary_markdown(plan: MigrationPlan) -> str:
    score = plan.kmp_plan.recommendation_score
    lines = [
        f"- Score: {score}/100 ({plan.kmp_plan.recommendation_level}).",
        f"- Guidance: {plan.kmp_plan.explanation or 'No KMP explanation recorded.'}",
    ]
    if plan.target_type in {"android_to_swiftui", "ios_swiftui"}:
        lines.append("- KMP is optional for this migration. It is useful only if you want shared Kotlin business logic.")
    if plan.target_type in {"kmp_helper_only", "kmp_helper"}:
        lines.append("- This mode only recommends KMP; it does not generate a converted app output.")
    return "\n".join(lines)


def _detailed_human_items(
    app_ir: AppIR,
    plan: MigrationPlan,
    manifests: list[GeneratedRepoManifest],
    ui_maps: list[ScreenshotUIMap],
) -> list[HumanInterventionItem]:
    items: list[HumanInterventionItem] = []
    generated_paths = [file.path.replace("\\", "/") for manifest in manifests for file in manifest.files]
    for text in plan.human_intervention_items:
        category = _human_category(text)
        items.append(
            HumanInterventionItem(
                title=_short_title(text),
                category=category,
                reason=text,
                source_evidence=_human_source_evidence(text, app_ir, ui_maps),
                affected_file=_human_affected_file(text, generated_paths),
                suggested_fix=_human_suggested_fix(text, category),
                priority=_human_priority(text),
                blocking=_human_blocking(text),
            )
        )
    if plan.target_type in {"android_to_swiftui", "ios_swiftui"} and plan.kmp_plan.recommendation_score > 0:
        items.append(
            HumanInterventionItem(
                title="KMP optional, not generated",
                category="KMP refactor",
                reason="SwiftUI app migration mode does not generate KMP output unless hybrid mode is selected.",
                source_evidence=app_ir.kmp_candidates[:6],
                affected_file="migration_plan.json",
                suggested_fix="Select Hybrid SwiftUI + KMP only if shared Kotlin business logic is a goal.",
                priority="low" if plan.kmp_plan.recommendation_score <= 60 else "medium",
                blocking=False,
            )
        )
    if not ui_maps:
        items.append(
            HumanInterventionItem(
                title="Missing screenshots",
                category="Missing screenshots",
                reason="No screenshots were supplied, so UI parity is a source-code-based approximation.",
                source_evidence=["screenshot_ui_map.json contains no screenshots"],
                affected_file="UI_PARITY_REPORT.json",
                suggested_fix="Upload representative Android/iOS screenshots and regenerate to improve visual matching.",
                priority="medium",
                blocking=False,
            )
        )
    if not items:
        items.append(
            HumanInterventionItem(
                title="Production review",
                category="Generated code review",
                reason="Generated code needs normal engineering review before release.",
                source_evidence=["generated_repo_manifest.json"],
                affected_file="generated/",
                suggested_fix="Run target-platform builds, tests, accessibility checks, and backend configuration review.",
                priority="medium",
                blocking=False,
            )
        )
    return items


def _group_human_items(items: list[HumanInterventionItem]) -> str:
    categories = [
        "Build/platform",
        "UI parity",
        "Missing screenshots",
        "Unsupported SDKs",
        "KMP refactor",
        "Generated code review",
        "Manual configuration",
    ]
    lines: list[str] = []
    for category in categories:
        bucket = [item for item in items if item.category == category]
        if not bucket:
            continue
        lines.append(f"### {category}")
        for item in bucket:
            evidence = ", ".join(item.source_evidence[:4]) or "No direct source evidence recorded"
            blocking = "blocking" if item.blocking else "non-blocking"
            lines.append(
                f"- **{item.title}** ({item.priority}, {blocking})\n"
                f"  - Reason: {item.reason}\n"
                f"  - Source evidence: {evidence}\n"
                f"  - Affected file: `{item.affected_file}`\n"
                f"  - Suggested fix: {item.suggested_fix}"
            )
    return "\n\n".join(lines) or "- No manual items detected, but production review is still required."


def _human_category(text: str) -> str:
    lowered = text.lower()
    if any(marker in lowered for marker in ["xcode", "build", "platform", "permission", "entitlement"]):
        return "Build/platform"
    if "screenshot" in lowered:
        return "Missing screenshots" if "no screenshot" in lowered or "missing" in lowered else "UI parity"
    if any(marker in lowered for marker in ["sdk", "firebase", "maps", "camera", "payments", "push", "auth"]):
        return "Unsupported SDKs"
    if "kmp" in lowered or "shared" in lowered or "commonmain" in lowered:
        return "KMP refactor"
    if any(marker in lowered for marker in ["api", "configuration", "base url", "session", "storage", "database"]):
        return "Manual configuration"
    return "Generated code review"


def _short_title(text: str) -> str:
    trimmed = text.strip().rstrip(".")
    return trimmed[:80] + ("..." if len(trimmed) > 80 else "")


def _human_source_evidence(text: str, app_ir: AppIR, ui_maps: list[ScreenshotUIMap]) -> list[str]:
    lowered = text.lower()
    evidence: list[str] = []
    if "screen" in lowered:
        evidence.extend(screen.source_files[0] for screen in app_ir.screens if screen.source_files)
    if any(marker in lowered for marker in ["api", "backend", "session"]):
        evidence.extend(f"{endpoint.method} {endpoint.path}" for endpoint in app_ir.api_endpoints)
    if "database" in lowered or "storage" in lowered:
        evidence.extend(app_ir.database_entities or app_ir.storage)
    if "screenshot" in lowered:
        evidence.extend(ui_map.screenshot_path for ui_map in ui_maps)
    if any(marker in lowered for marker in ["kmp", "shared", "business", "rules"]):
        evidence.extend(app_ir.kmp_candidates or app_ir.business_logic_items)
    return evidence[:8]


def _human_affected_file(text: str, generated_paths: list[str]) -> str:
    lowered = text.lower()
    if "api" in lowered:
        return next((path for path in generated_paths if "APIService" in path or "ApiClient" in path), "generated service/API files")
    if "screen" in lowered or "ui" in lowered:
        return next((path for path in generated_paths if "/Screens/" in path), "generated screen files")
    if "kmp" in lowered or "shared" in lowered:
        return next((path for path in generated_paths if "kmp_shared_module" in path), "KMP_RECOMMENDATION_REPORT.md")
    if "database" in lowered or "storage" in lowered:
        return next((path for path in generated_paths if "/Repositories/" in path), "generated repository files")
    return "generated/"


def _human_suggested_fix(text: str, category: str) -> str:
    if category == "Missing screenshots":
        return "Upload screenshots for representative screens and regenerate the job."
    if category == "UI parity":
        return "Compare generated SwiftUI/Compose screens against source screenshots and adjust layout/style."
    if category == "Unsupported SDKs":
        return "Replace or configure the platform SDK manually in the target platform."
    if category == "KMP refactor":
        return "Move only pure Kotlin models/use cases/interfaces to commonMain; keep platform SDK and UI code native."
    if category == "Manual configuration":
        return "Wire real backend URLs, authentication, storage, and environment configuration from the source project."
    if category == "Build/platform":
        return "Run the generated app on the required native toolchain and resolve platform-specific setup."
    return "Review generated files, add tests, and complete production-specific behavior."


def _human_priority(text: str) -> str:
    lowered = text.lower()
    if any(marker in lowered for marker in ["auth", "api", "database", "storage", "build failed", "permission"]):
        return "high"
    if any(marker in lowered for marker in ["screenshot", "style", "accessibility", "kmp"]):
        return "medium"
    return "low"


def _human_blocking(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in ["auth", "api", "database", "build failed", "permission", "no confident screens"])


def _kmp_file_map(app_ir: AppIR, plan: MigrationPlan) -> dict:
    return {
        "score": plan.kmp_plan.recommendation_score,
        "level": plan.kmp_plan.recommendation_level,
        "commonMain": [
            {"source": source, "target": "shared/src/commonMain/kotlin/models", "reason": "pure Kotlin data model"}
            for model in app_ir.models
            for source in (model.source_files or [model.name])
        ]
        + [
            {"source": item, "target": "shared/src/commonMain/kotlin/usecases", "reason": "business logic candidate"}
            for item in app_ir.business_logic_items
        ],
        "androidMain": [
            {"source": item, "target": "shared/src/androidMain/kotlin", "reason": "platform-specific feature or dependency"}
            for item in app_ir.platform_features + plan.kmp_plan.blocking_dependencies
        ],
        "keepNative": plan.kmp_plan.keep_native_modules,
    }


def _kmp_refactor_plan(app_ir: AppIR, plan: MigrationPlan) -> dict:
    return {
        "score": plan.kmp_plan.recommendation_score,
        "level": plan.kmp_plan.recommendation_level,
        "estimated_effort": plan.kmp_plan.estimated_effort,
        "reusable_modules": plan.kmp_plan.reusable_modules,
        "blocking_dependencies": plan.kmp_plan.blocking_dependencies,
        "steps": plan.kmp_plan.step_by_step_plan,
        "risks": plan.kmp_plan.risks,
    }


def _kmp_recommendation_markdown(app_ir: AppIR, plan: MigrationPlan) -> str:
    common = _kmp_file_map(app_ir, plan)
    common_lines = "\n".join(f"- {item['source']} -> {item['target']}: {item['reason']}" for item in common["commonMain"]) or "- No strong commonMain candidates."
    android_lines = "\n".join(f"- {item['source']} -> {item['target']}: {item['reason']}" for item in common["androidMain"]) or "- No blocking Android-only files detected."
    steps = "\n".join(f"{index + 1}. {step}" for index, step in enumerate(plan.kmp_plan.step_by_step_plan)) or "1. No KMP refactor recommended right now."
    return f"""# KMP Recommendation Report

## Recommendation

- Score: {plan.kmp_plan.recommendation_score}/100
- Level: {plan.kmp_plan.recommendation_level}
- Estimated effort: {plan.kmp_plan.estimated_effort}
- Explanation: {plan.kmp_plan.explanation}

## Move To commonMain

{common_lines}

## Keep In androidMain / Native Layers

{android_lines}

## Step-By-Step Plan

{steps}

## Mode Note

{"KMP helper mode is advisory only; no converted app scaffold was generated." if plan.target_type in {"kmp_helper_only", "kmp_helper"} else "Hybrid mode generated KMP scaffolding alongside the native app scaffold."}
"""
