from pathlib import Path

from app.analyzers.android_repo_scanner import resolve_repo_screenshots
from app.analyzers.android_analyzer import analyze_android_repo
from app.analyzers.flutter_analyzer import analyze_flutter_repo
from app.analyzers.ios_analyzer import analyze_ios_repo
from app.analyzers.repo_ingestor import ingest_repo
from app.analyzers.source_detector import detect_source_type
from app.generators.kmp_generator import generate_kmp_scaffold
from app.generators.kotlin_compose_generator import generate_kotlin_compose_app
from app.generators.repo_aware_reports import write_repo_aware_reports
from app.generators.report_generator import write_pipeline_reports
from app.generators.swiftui_generator import generate_swiftui_app
from app.planners.migration_planner import create_migration_plan
from app.schemas.app_ir import AppIR, DetectedSourceType
from app.schemas.job import JobInput, MigrationTarget
from app.schemas.reports import GeneratedRepoManifest
from app.ui.screenshot_analyzer import analyze_screenshots
from app.ui.ui_parity_models import ScreenBlueprint
from app.verifier.parity_scorer import score_parity
from app.verifier.structure_verifier import verify_generated_structure


def run_full_pipeline(job_input: JobInput, output_dir: Path) -> dict:
    source_dir = ingest_repo(job_input, output_dir / "work")
    app_ir = analyze_source(source_dir)
    screenshot_inputs = _resolved_screenshot_inputs(source_dir, job_input.screenshots)
    screenshot_maps = analyze_screenshots(screenshot_inputs)
    for ui_map in screenshot_maps:
        if ui_map.confidence < 0.45:
            app_ir.risk_items.append(f"Screenshot UI map is lightweight/low-confidence visual evidence: {ui_map.screenshot_path}")

    plan = create_migration_plan(app_ir, job_input.target, ui_maps=screenshot_maps)
    manifests = generate_targets(app_ir, job_input.target, output_dir / "generated")
    parity = score_parity(app_ir, plan, manifests)
    write_pipeline_reports(output_dir, app_ir, plan, manifests, parity, ui_maps=screenshot_maps)
    write_repo_aware_reports(output_dir, source_dir, app_ir, manifests, ui_maps=screenshot_maps)
    issues = verify_generated_structure(output_dir, app_ir, plan, manifests)
    return {
        "app_ir": app_ir,
        "migration_plan": plan,
        "parity_report": parity,
        "manifests": manifests,
        "verification_issues": issues,
    }


def _resolved_screenshot_inputs(source_dir: Path, screenshots: list[str]) -> list[str]:
    resolved = []
    for item in resolve_repo_screenshots(source_dir, screenshots):
        path = Path(item["path"])
        resolved_path = path if path.is_absolute() else source_dir / path
        if item.get("exists"):
            resolved.append(str(resolved_path))
    return resolved or screenshots


def analyze_source(source_dir: Path) -> AppIR:
    detected = detect_source_type(source_dir)
    return analyze_detected_source(source_dir, detected)


def analyze_detected_source(source_dir: Path, detected: DetectedSourceType) -> AppIR:
    if detected == DetectedSourceType.android:
        return analyze_android_repo(source_dir)
    if detected == DetectedSourceType.flutter:
        return analyze_flutter_repo(source_dir)
    if detected == DetectedSourceType.ios:
        return analyze_ios_repo(source_dir)
    return AppIR(
        app_name=source_dir.name,
        detected_source_type=DetectedSourceType.unknown,
        risk_items=["Unable to detect Android, iOS, or Flutter source type from deterministic signals."],
    )


def generate_targets(
    app_ir: AppIR,
    target: MigrationTarget,
    output_dir: Path,
    ui_blueprints: list[ScreenBlueprint] | None = None,
) -> list[GeneratedRepoManifest]:
    manifests: list[GeneratedRepoManifest] = []
    if target in {MigrationTarget.android_to_swiftui, MigrationTarget.ios_swiftui, MigrationTarget.flutter_to_swiftui, MigrationTarget.flutter_to_ios}:
        manifests.append(generate_swiftui_app(app_ir, output_dir, ui_blueprints=ui_blueprints))
        if app_ir.detected_source_type == DetectedSourceType.android and app_ir.kmp_candidates:
            manifests.append(generate_kmp_scaffold(app_ir, output_dir))
    elif target in {MigrationTarget.ios_to_compose, MigrationTarget.android_kotlin, MigrationTarget.flutter_to_compose, MigrationTarget.flutter_to_android}:
        manifests.append(generate_kotlin_compose_app(app_ir, output_dir, ui_blueprints=ui_blueprints))
    elif target == MigrationTarget.hybrid_swiftui_kmp:
        manifests.append(generate_swiftui_app(app_ir, output_dir, ui_blueprints=ui_blueprints))
        manifests.append(generate_kmp_scaffold(app_ir, output_dir))
    elif target in {MigrationTarget.kmp_helper_only, MigrationTarget.kmp_helper}:
        manifests.append(
            GeneratedRepoManifest(generator="kmp_advisor", target_type="kmp_helper_only", files=[])
        )
    return manifests
