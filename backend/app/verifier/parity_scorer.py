from app.schemas.app_ir import AppIR, ScreenRole
from app.schemas.migration_plan import MigrationPlan
from app.schemas.reports import GeneratedRepoManifest, ParityReport


def score_parity(app_ir: AppIR, plan: MigrationPlan, manifests: list[GeneratedRepoManifest]) -> ParityReport:
    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    generated_paths = " ".join(file.path for manifest in manifests for file in manifest.files)
    screen_hits = sum(1 for screen in real_screens if screen.name in generated_paths)
    model_hits = sum(1 for model in app_ir.models if model.name in generated_paths)
    api_stub_hit = 1 if app_ir.api_endpoints and ("ApiService" in generated_paths or "ApiClient" in generated_paths) else 0
    nav_hit = 1 if app_ir.navigation and ("AppNav" in generated_paths or "ContentView" in generated_paths) else 0

    screen_coverage = _ratio(screen_hits, len(real_screens))
    model_coverage = _ratio(model_hits, len(app_ir.models))
    api_coverage = 1.0 if not app_ir.api_endpoints else float(api_stub_hit)
    nav_coverage = 1.0 if not app_ir.navigation else float(nav_hit)
    manual_risk_score = min(1.0, len(plan.human_intervention_items) / 10)

    missing = []
    if screen_coverage < 1:
        missing.append("Some detected screens do not have generated screen files.")
    if model_coverage < 1:
        missing.append("Some detected models do not have generated model files.")
    if api_coverage < 1:
        missing.append("Some API endpoints do not have generated service stubs.")
    for feature in plan.unsupported_features:
        missing.append(f"Unsupported feature requires manual parity work: {feature}")

    return ParityReport(
        screen_coverage=screen_coverage,
        model_coverage=model_coverage,
        api_stub_coverage=api_coverage,
        navigation_coverage=nav_coverage,
        manual_risk_score=manual_risk_score,
        missing_items=missing,
    )


def _ratio(value: int, total: int) -> float:
    return 1.0 if total == 0 else value / total
