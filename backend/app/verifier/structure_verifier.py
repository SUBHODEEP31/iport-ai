from pathlib import Path

from app.schemas.app_ir import AppIR, ScreenRole
from app.schemas.migration_plan import MigrationPlan
from app.schemas.reports import GeneratedRepoManifest


def verify_generated_structure(output_dir: Path, app_ir: AppIR, plan: MigrationPlan, manifests: list[GeneratedRepoManifest]) -> list[str]:
    issues: list[str] = []
    required = [
        output_dir / "app_ir.json",
        output_dir / "migration_plan.json",
        output_dir / "MIGRATION_REPORT.md",
        output_dir / "HUMAN_INTERVENTION_REPORT.md",
        output_dir / "PARITY_REPORT.json",
        output_dir / "generated_repo_manifest.json",
    ]
    for path in required:
        if not path.exists():
            issues.append(f"Missing required report file: {path.name}")

    generated_paths = " ".join(file.path for manifest in manifests for file in manifest.files)
    for screen in [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]:
        if screen.name not in generated_paths and not any(screen.name in item for item in plan.human_intervention_items):
            issues.append(f"Screen lacks generated output or manual item: {screen.name}")

    if app_ir.api_endpoints and "ApiService" not in generated_paths and "ApiClient" not in generated_paths:
        issues.append("API endpoints detected but no service stub was generated.")

    for feature in plan.unsupported_features:
        if not any(feature in item for item in plan.human_intervention_items):
            issues.append(f"Unsupported feature is not represented in human intervention items: {feature}")

    return issues
