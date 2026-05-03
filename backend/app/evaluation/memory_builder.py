from pathlib import Path

from app.memory.migration_memory import MigrationMemoryPattern
from app.schemas.app_ir import AppIR, ScreenRole
from app.schemas.build_verification import BuildVerificationReport, RepairReport
from app.schemas.migration_plan import MigrationPlan
from app.schemas.reports import GeneratedRepoManifest
from app.ui.ui_parity_models import UIParityReport


def build_memory_pattern(
    job_id: str,
    app_ir: AppIR,
    plan: MigrationPlan,
    manifests: list[GeneratedRepoManifest],
    build_report: BuildVerificationReport | None = None,
    repair_report: RepairReport | None = None,
    ui_parity_report: UIParityReport | None = None,
) -> MigrationMemoryPattern:
    repair_results = [f"{attempt.status}: {attempt.message}" for attempt in (repair_report.attempts if repair_report else [])]
    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    return MigrationMemoryPattern(
        pattern_id=job_id,
        source_framework=app_ir.detected_source_type.value,
        target_framework=plan.target_type,
        source_type=app_ir.detected_source_type.value,
        target_type=plan.target_type,
        dependencies=[dependency.name for dependency in app_ir.dependencies],
        screens=[screen.name for screen in real_screens],
        models=[model.name for model in app_ir.models],
        api_endpoints=[f"{endpoint.method} {endpoint.path}" for endpoint in app_ir.api_endpoints],
        business_logic_items=app_ir.business_logic_items,
        screens_detected=[screen.type.value for screen in real_screens],
        kmp_candidates=app_ir.kmp_candidates + plan.kmp_plan.reusable_modules,
        vision_components=[component for blueprint in (ui_parity_report.blueprints if ui_parity_report else []) for component in [item.type for item in blueprint.component_tree]],
        generated_files=[_relative_name(file.path) for manifest in manifests for file in manifest.files],
        ui_parity_score=ui_parity_report.estimated_ui_similarity if ui_parity_report else 0.0,
        build_status=build_report.overall_status if build_report else "unknown",
        repair_results=repair_results,
        repair_fixes=[fixed for attempt in (repair_report.attempts if repair_report else []) for fixed in attempt.errors_fixed],
        human_intervention_items=plan.human_intervention_items,
        notes=" ".join(app_ir.source_frameworks + app_ir.platform_features + app_ir.state_management + app_ir.business_logic_items),
    )


def _relative_name(path: str) -> str:
    return Path(path).name
