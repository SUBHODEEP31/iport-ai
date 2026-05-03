import re
from pathlib import Path

from app.schemas.app_ir import AppIR, ScreenRole
from app.schemas.build_verification import BuildVerificationReport
from app.schemas.evaluation import HallucinationGuardReport, MigrationQualityScore
from app.schemas.migration_plan import MigrationPlan
from app.schemas.reports import GeneratedRepoManifest, ParityReport
from app.ui.ui_parity_models import UIParityReport


def score_migration_quality(
    app_ir: AppIR,
    plan: MigrationPlan,
    manifests: list[GeneratedRepoManifest],
    parity: ParityReport,
    hallucination_report: HallucinationGuardReport,
    build_report: BuildVerificationReport | None = None,
    ui_parity_report: UIParityReport | None = None,
) -> MigrationQualityScore:
    generated_files_count = sum(len(manifest.files) for manifest in manifests)
    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    expected_files = max(1, len(real_screens) + len(app_ir.models) + (1 if app_ir.api_endpoints else 0))
    generated_file_coverage = min(1.0, generated_files_count / expected_files)
    kmp_quality = _kmp_quality(app_ir, plan)
    build_score = _build_score(build_report)
    hallucination_score = hallucination_report.hallucination_risk_score
    ui_parity = ui_parity_report.estimated_ui_similarity if ui_parity_report else 0.5
    feature_coverage = _feature_coverage(app_ir, plan)
    penalties = _quality_penalties(manifests, hallucination_report, ui_parity_report)
    feature_coverage = max(0.2, feature_coverage - penalties["feature"])
    ui_parity = max(0.0, ui_parity - penalties["ui"])
    generated_file_coverage = max(0.0, generated_file_coverage - penalties["generated_files"])
    overall = _average(
        [
            feature_coverage,
            parity.screen_coverage,
            parity.model_coverage,
            parity.api_stub_coverage,
            ui_parity,
            kmp_quality,
            generated_file_coverage,
            build_score,
            1.0 - hallucination_score,
        ]
    )
    return MigrationQualityScore(
        screen_coverage=round(parity.screen_coverage, 3),
        model_coverage=round(parity.model_coverage, 3),
        api_coverage=round(parity.api_stub_coverage, 3),
        feature_coverage=round(feature_coverage, 3),
        ui_parity_estimate=round(ui_parity, 3),
        kmp_candidate_quality=round(kmp_quality, 3),
        generated_file_coverage=round(generated_file_coverage, 3),
        build_readiness=round(build_score, 3),
        build_readiness_score=round(build_score, 3),
        hallucination_risk_score=round(hallucination_score, 3),
        human_intervention_count=len(plan.human_intervention_items),
        overall_score=round(overall, 3),
    )


def _kmp_quality(app_ir: AppIR, plan: MigrationPlan) -> float:
    if not app_ir.kmp_candidates and not (app_ir.models or app_ir.api_endpoints or app_ir.business_logic_items):
        return 1.0
    signals = 0
    if plan.kmp_plan.reusable_modules:
        signals += 1
    if plan.kmp_plan.keep_native_modules:
        signals += 1
    if plan.kmp_plan.explanation:
        signals += 1
    return signals / 3


def _build_score(report: BuildVerificationReport | None) -> float:
    if not report:
        return 0.5
    if report.overall_status == "passed":
        return 1.0
    if report.overall_status == "structural_only":
        return 0.75
    if report.overall_status in {"partial", "skipped"}:
        return 0.55
    return 0.25


def _feature_coverage(app_ir: AppIR, plan: MigrationPlan) -> float:
    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    signals = len(real_screens) + len(app_ir.models) + len(app_ir.api_endpoints) + len(app_ir.business_logic_items)
    if signals == 0:
        return 0.75
    manual_penalty = min(0.35, len(plan.human_intervention_items) * 0.03)
    return max(0.2, min(1.0, 0.9 - manual_penalty))


def _quality_penalties(
    manifests: list[GeneratedRepoManifest],
    hallucination_report: HallucinationGuardReport,
    ui_parity_report: UIParityReport | None,
) -> dict[str, float]:
    penalties = {"feature": 0.0, "ui": 0.0, "generated_files": 0.0}
    if ui_parity_report and ui_parity_report.estimate_basis in {"template-based estimate", "source-code-based UI approximation"}:
        penalties["feature"] += 0.05
    if _has_placeholder_screen_text(manifests):
        penalties["feature"] += 0.18
        penalties["ui"] += 0.15
    if _has_duplicate_swift_properties(manifests):
        penalties["feature"] += 0.12
        penalties["generated_files"] += 0.1
    if any(item.item_type == "api" for item in hallucination_report.risk_items):
        penalties["feature"] += 0.1
    return penalties


def _has_placeholder_screen_text(manifests: list[GeneratedRepoManifest]) -> bool:
    placeholder_markers = [
        "Generated screen scaffold",
        "Review source UI and replace placeholders",
        "Generated detail placeholder",
        "Generated scaffold",
        "Manual UI review required",
    ]
    for path in _swift_paths(manifests):
        normalized = str(path).replace("\\", "/")
        if "/Screens/" not in normalized or not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if any(marker in text for marker in placeholder_markers):
            return True
    return False


def _has_duplicate_swift_properties(manifests: list[GeneratedRepoManifest]) -> bool:
    for path in _swift_paths(manifests):
        if path.exists() and _duplicate_properties(path.read_text(encoding="utf-8", errors="ignore")):
            return True
    return False


def _duplicate_properties(text: str) -> set[str]:
    names = re.findall(r"^\s*(?:@[A-Za-z0-9_()\".,: ]+\s+)*(?:private\s+)?(?:var|let)\s+([A-Za-z_][A-Za-z0-9_]*)\s*:", text, re.MULTILINE)
    return {name for name in names if names.count(name) > 1}


def _swift_paths(manifests: list[GeneratedRepoManifest]) -> list[Path]:
    return [Path(file.path) for manifest in manifests for file in manifest.files if file.path.endswith(".swift")]


def _average(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0
