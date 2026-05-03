from pathlib import Path

from app.schemas.app_ir import AppIR, ScreenRole
from app.schemas.evaluation import HallucinationGuardReport, HallucinationRiskItem
from app.schemas.migration_plan import MigrationPlan
from app.schemas.reports import GeneratedRepoManifest
from app.schemas.ui_map import ScreenshotUIMap


def run_hallucination_guard(
    app_ir: AppIR,
    plan: MigrationPlan,
    manifests: list[GeneratedRepoManifest],
    ui_maps: list[ScreenshotUIMap] | None = None,
) -> HallucinationGuardReport:
    risks: list[HallucinationRiskItem] = []
    evidence: list[str] = []
    ui_screen_names = {Path(ui_map.screenshot_path).stem.lower() for ui_map in (ui_maps or [])}
    ui_screen_types = {ui_map.inferred_screen_type.lower() for ui_map in (ui_maps or [])}
    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    screen_names = {screen.name.lower() for screen in real_screens}
    screen_types = {screen.type.value.lower() for screen in real_screens}
    model_names = {model.name.lower() for model in app_ir.models}
    endpoint_evidence = {endpoint.path.lower() for endpoint in app_ir.api_endpoints}
    unsupported_text = " ".join(plan.human_intervention_items + plan.unsupported_features).lower()

    for file_path in _manifest_paths(manifests):
        normalized = file_path.replace("\\", "/").lower()
        stem = Path(normalized).stem.lower()
        if "/screens/" in normalized and stem not in screen_names and stem not in ui_screen_names and stem.replace("screen", "") not in ui_screen_types:
            risks.append(HallucinationRiskItem(item_type="screen", name=Path(file_path).name, reason="Generated screen has no AppIR or screenshot evidence."))
        elif "/screens/" in normalized:
            evidence.append(f"screen:{Path(file_path).name}")

        if "/models/" in normalized and stem not in model_names and stem not in {"generatedmodel", "previewdata"}:
            risks.append(HallucinationRiskItem(item_type="model", name=Path(file_path).name, reason="Generated model has no detected model or explicit plan evidence."))
        elif "/models/" in normalized:
            evidence.append(f"model:{Path(file_path).name}")

        if any(marker in normalized for marker in ["apiservice", "apiclient", "/network/"]) and not endpoint_evidence:
            risks.append(HallucinationRiskItem(item_type="api", name=Path(file_path).name, reason="Generated API client exists but no source endpoints were detected."))
        elif any(marker in normalized for marker in ["apiservice", "apiclient", "/network/"]):
            evidence.append(f"api:{Path(file_path).name}")

    missing_unsupported = [
        feature for feature in app_ir.platform_features + app_ir.platform_risks + app_ir.auth if _is_risky(feature) and feature.lower() not in unsupported_text
    ]
    covered_unsupported = [
        feature for feature in app_ir.platform_features + app_ir.platform_risks + app_ir.auth if _is_risky(feature) and feature.lower() in unsupported_text
    ]
    for feature in missing_unsupported:
        risks.append(
            HallucinationRiskItem(
                item_type="unsupported_feature",
                name=feature,
                reason="Risky platform feature was detected but not listed for human intervention.",
                severity="high",
            )
        )

    risk_score = min(1.0, len(risks) / max(1, len(evidence) + len(risks)))
    return HallucinationGuardReport(
        risk_items=risks,
        evidence_backed_items=sorted(set(evidence)),
        unsupported_features_covered=sorted(set(covered_unsupported)),
        unsupported_features_missing=sorted(set(missing_unsupported)),
        hallucination_risk_score=round(risk_score, 3),
        summary=(
            "Generated artifacts are evidence-backed." if not risks else f"{len(risks)} generated or risky items need evidence review."
        ),
    )


def _manifest_paths(manifests: list[GeneratedRepoManifest]) -> list[str]:
    return [file.path for manifest in manifests for file in manifest.files]


def _is_risky(value: str) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in ["firebase", "auth", "maps", "camera", "payment", "notification", "healthkit", "location", "keychain"])
