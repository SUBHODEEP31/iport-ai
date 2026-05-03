from app.planners.kmp_advisor import advise_kmp
from app.memory.migration_memory import MemoryRetrievalResult
from app.planners.native_strategy_advisor import recommend_native_strategy
from app.schemas.app_ir import AppIR, ScreenRole, ScreenType
from app.schemas.job import MigrationTarget
from app.schemas.migration_plan import FileMapping, MigrationPlan
from app.schemas.ui_map import ScreenshotUIMap

RISKY_FEATURES = {"firebase", "auth", "maps", "payments", "camera", "push_notifications", "background_services", "maps_or_location"}


def create_migration_plan(
    app_ir: AppIR,
    target: MigrationTarget,
    ui_maps: list[ScreenshotUIMap] | None = None,
    memory_patterns: MemoryRetrievalResult | None = None,
) -> MigrationPlan:
    strategy, rationale, confidence = recommend_native_strategy(app_ir, target.value)
    kmp_plan = advise_kmp(app_ir)
    unsupported = _unsupported_features(app_ir)
    human_items = _human_intervention_items(app_ir, target.value, unsupported)
    generated_targets = _generated_targets(target)
    screenshot_risks, screenshot_human_items, screenshot_rationale, confidence_delta = _screenshot_plan_adjustments(app_ir, ui_maps or [])

    if target in {MigrationTarget.android_to_swiftui, MigrationTarget.ios_swiftui} and app_ir.detected_source_type.value == "android":
        rationale.append("Android source can inform SwiftUI screens, models, API stubs, and optional KMP shared logic.")
        rationale.append("KMP is optional for this migration. It is useful only if you want shared Kotlin business logic.")
    if target == MigrationTarget.hybrid_swiftui_kmp:
        rationale.append("Hybrid mode explicitly generates both SwiftUI and KMP scaffolds.")
    if target in {MigrationTarget.kmp_helper_only, MigrationTarget.kmp_helper}:
        rationale.append("KMP helper mode is advisory only; no converted target app scaffold will be generated.")
    if target in {MigrationTarget.flutter_to_swiftui, MigrationTarget.flutter_to_compose, MigrationTarget.flutter_to_ios, MigrationTarget.flutter_to_android}:
        rationale.append("Widget extraction will guide native UI shape, but state management and plugin behavior need manual review.")

    if unsupported:
        confidence = min(confidence, 0.55)
    if app_ir.business_logic_items:
        rationale.append("Deterministic analysis found business logic that can guide shared validation/use-case migration.")
        confidence = min(1.0, confidence + 0.04)
    if app_ir.view_models or app_ir.repositories or app_ir.use_cases:
        rationale.append("Source architecture layers were detected: ViewModels, repositories, or use cases.")
        confidence = min(1.0, confidence + 0.03)
    if app_ir.platform_risks:
        confidence = min(confidence, 0.62)
    confidence = max(0.0, min(1.0, confidence + confidence_delta))
    rationale.extend(screenshot_rationale)
    human_items.extend(screenshot_human_items)
    memory_rationale, memory_human_items, memory_kmp_modules, memory_confidence = _memory_plan_adjustments(memory_patterns)
    rationale.extend(memory_rationale)
    human_items.extend(memory_human_items)
    if memory_kmp_modules:
        kmp_plan.reusable_modules = sorted(set(kmp_plan.reusable_modules + memory_kmp_modules))
        kmp_plan.explanation = (
            kmp_plan.explanation
            + " Retrieved migration memory also supports these shared logic candidates: "
            + ", ".join(memory_kmp_modules)
            + "."
        )
    confidence = max(0.0, min(1.0, confidence + memory_confidence))

    return MigrationPlan(
        source_type=app_ir.detected_source_type.value,
        target_type=target.value,
        recommended_strategy=strategy,
        rationale=rationale,
        generated_targets=generated_targets,
        kmp_plan=kmp_plan,
        file_mappings=_file_mappings(app_ir, target),
        unsupported_features=unsupported,
        human_intervention_items=sorted(set(human_items)),
        confidence_score=confidence,
    )


def _generated_targets(target: MigrationTarget) -> list[str]:
    if target in {MigrationTarget.android_to_swiftui, MigrationTarget.ios_swiftui, MigrationTarget.flutter_to_swiftui, MigrationTarget.flutter_to_ios}:
        return ["swiftui_app"]
    if target in {MigrationTarget.ios_to_compose, MigrationTarget.android_kotlin, MigrationTarget.flutter_to_compose, MigrationTarget.flutter_to_android}:
        return ["kotlin_compose_app"]
    if target == MigrationTarget.hybrid_swiftui_kmp:
        return ["swiftui_app", "kmp_shared_module"]
    if target in {MigrationTarget.kmp_helper_only, MigrationTarget.kmp_helper}:
        return ["kmp_advice"]
    return []


def _file_mappings(app_ir: AppIR, target: MigrationTarget) -> list[FileMapping]:
    extension = ".swift" if target in {MigrationTarget.android_to_swiftui, MigrationTarget.ios_swiftui, MigrationTarget.flutter_to_swiftui, MigrationTarget.flutter_to_ios, MigrationTarget.hybrid_swiftui_kmp} else ".kt"
    if target in {MigrationTarget.kmp_helper_only, MigrationTarget.kmp_helper}:
        extension = ".kt"
    mappings: list[FileMapping] = []
    for screen in [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]:
        source = screen.source_files[0] if screen.source_files else "unknown"
        mappings.append(FileMapping(source=source, target=f"screens/{screen.name}{extension}", notes="Source-grounded screen translation; verify behavior and styling."))
    for model in app_ir.models:
        source = model.source_files[0] if model.source_files else "unknown"
        mappings.append(FileMapping(source=source, target=f"models/{model.name}{extension}", notes="Generated model scaffold; verify serialization and optionality."))
    return mappings


def _unsupported_features(app_ir: AppIR) -> list[str]:
    unsupported = []
    for item in app_ir.platform_features + app_ir.auth:
        if any(marker in item.lower() for marker in RISKY_FEATURES):
            unsupported.append(item)
    return sorted(set(unsupported))


def _human_intervention_items(app_ir: AppIR, target_type: str, unsupported: list[str]) -> list[str]:
    items = [
        "Review generated UI for product-specific styling, copy, accessibility, and navigation edge cases.",
        "Validate API request/response models and authentication/session handling.",
    ]
    if target_type == "kmp_helper":
        items.append("Decide which generated shared interfaces should be adopted before moving platform code.")
    for feature in unsupported:
        items.append(f"Manually migrate or replace platform feature: {feature}.")
    if app_ir.permissions:
        items.append("Map Android permissions to iOS privacy strings or native Android runtime permission flows.")
    if app_ir.storage:
        items.append("Verify local storage schema, migrations, encryption, and offline behavior.")
    if app_ir.database_entities:
        items.append("Review database entities, DAOs, and migrations before porting persistence.")
    if app_ir.view_models:
        items.append("Map ViewModel state ownership and lifecycle behavior to the target platform.")
    if app_ir.repositories:
        items.append("Verify repository boundaries, caching behavior, and error handling.")
    if app_ir.use_cases or app_ir.business_logic_items:
        items.append("Port and unit-test extracted business rules/use cases before relying on generated UI.")
    for risk in app_ir.platform_risks:
        items.append(f"Manually review platform risk: {risk}.")
    if not [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]:
        items.append("No confident screens detected; add manual screen inventory before generation is trusted.")
    for screen in [screen for screen in app_ir.screens if screen.role == ScreenRole.screen and not screen.compose_ui_tree]:
        items.append(f"Screen {screen.name} lacked extractable Compose UI tree; review generated SwiftUI manually.")
    return sorted(set(items))


def _screenshot_plan_adjustments(app_ir: AppIR, ui_maps: list[ScreenshotUIMap]) -> tuple[list[str], list[str], list[str], float]:
    if not ui_maps:
        return [], [], [], 0.0

    risks: list[str] = []
    human_items: list[str] = []
    rationale: list[str] = []
    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    source_types = {screen.type for screen in real_screens}
    visual_types = {_screen_type_from_value(ui_map.inferred_screen_type) for ui_map in ui_maps}
    strong_visual_types = {screen_type for screen_type in visual_types if screen_type in {ScreenType.login, ScreenType.form, ScreenType.list}}
    confidence_delta = 0.0

    if strong_visual_types:
        rationale.append(
            "Screenshot analysis provides extra UI evidence for "
            + ", ".join(sorted(screen_type.value for screen_type in strong_visual_types))
            + " screens."
        )
        confidence_delta += 0.03
    if len(ui_maps) > len(real_screens):
        risks.append("Screenshots indicate additional UI screens not found in source analysis.")
        human_items.append("Screenshots indicate additional UI screens not found in source analysis.")
        confidence_delta -= 0.05
    disagreement = sorted(screen_type.value for screen_type in visual_types if screen_type != ScreenType.unknown and screen_type not in source_types)
    if disagreement and real_screens:
        human_items.append("Review screenshot/source mismatch for inferred screens: " + ", ".join(disagreement) + ".")
        confidence_delta -= 0.03
    for risk in risks:
        if risk not in app_ir.risk_items:
            app_ir.risk_items.append(risk)
    return risks, human_items, rationale, confidence_delta


def _screen_type_from_value(value: str) -> ScreenType:
    try:
        return ScreenType(value)
    except ValueError:
        return ScreenType.unknown


def _memory_plan_adjustments(memory_patterns: MemoryRetrievalResult | None) -> tuple[list[str], list[str], list[str], float]:
    if not memory_patterns or not memory_patterns.patterns:
        return [], [], [], 0.0
    best = memory_patterns.patterns[0]
    rationale = [
        f"Retrieved {len(memory_patterns.patterns)} similar migration memory pattern(s); best match score {best.similarity_score:.2f}."
    ]
    human_items: list[str] = []
    kmp_modules: list[str] = []
    for item in memory_patterns.patterns:
        kmp_modules.extend(item.pattern.kmp_candidates[:3])
        human_items.extend(item.pattern.human_intervention_items[:2])
    if best.pattern.build_status in {"failed", "partial"}:
        human_items.append(f"Past similar migration had build status {best.pattern.build_status}; review generated build setup carefully.")
    return rationale, sorted(set(human_items)), sorted(set(kmp_modules)), min(0.03, best.similarity_score * 0.03)
