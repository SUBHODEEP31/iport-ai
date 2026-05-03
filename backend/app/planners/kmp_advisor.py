from app.schemas.app_ir import AppIR, ScreenRole
from app.schemas.migration_plan import KMPPlan


def advise_kmp(app_ir: AppIR) -> KMPPlan:
    reusable: list[str] = []
    keep_native: list[str] = []
    risks: list[str] = []

    if app_ir.models:
        reusable.append("data models")
    if app_ir.api_endpoints:
        reusable.append("API clients and DTO mapping")
    if app_ir.business_rules or app_ir.business_logic_items:
        reusable.append("validation and business rules")
    if app_ir.repositories:
        reusable.append("repository interfaces")
    if app_ir.use_cases:
        reusable.append("use case/interactor logic")
    if app_ir.storage:
        reusable.append("database abstractions where platform bindings are simple")

    keep_native.extend(["native UI", "navigation shell", "permissions and entitlements"])
    blockers: list[str] = []
    for dependency in app_ir.dependencies:
        lowered = dependency.name.lower()
        if any(marker in lowered for marker in ["androidx.compose", "play-services", "firebase", "room", "camera", "billing"]):
            blockers.append(dependency.name)
    for feature in app_ir.platform_features + app_ir.platform_risks:
        if feature in {"camera", "maps", "payments", "push_notifications", "background_services", "maps_or_location"} or any(marker in feature.lower() for marker in ["dependency", "permission", "platform-specific"]):
            keep_native.append(feature)
            risks.append(f"{feature} should stay native or receive dedicated platform wrappers.")

    score = _recommendation_score(app_ir, blockers)
    level = _recommendation_level(score)
    should_use = score >= 61 and app_ir.detected_source_type.value == "android"
    common_files = []
    if app_ir.models:
        common_files.append("src/commonMain/kotlin/models")
    if app_ir.api_endpoints:
        common_files.append("src/commonMain/kotlin/network")
        common_files.append("src/commonMain/kotlin/repositories")
    if app_ir.business_rules or app_ir.business_logic_items or app_ir.use_cases:
        common_files.append("src/commonMain/kotlin/usecases")

    return KMPPlan(
        should_use_kmp=should_use,
        recommendation_score=score,
        recommendation_level=level,
        reusable_modules=sorted(set(reusable)),
        keep_native_modules=sorted(set(keep_native)),
        commonMain_files=common_files,
        androidMain_files=["src/androidMain/kotlin/platform"] if should_use else [],
        iosMain_files=["src/iosMain/kotlin/platform"] if should_use else [],
        blocking_dependencies=sorted(set(blockers)),
        estimated_effort=_estimated_effort(score, blockers, app_ir),
        step_by_step_plan=_step_plan(app_ir, score),
        risks=risks,
        explanation=(
            _explanation_for_score(score)
            + " KMP is useful for source-agnostic models, API/repository layers, and pure business logic. "
            + "UI, permissions, SDK setup, and hardware integrations should remain native."
        ),
    )


def _recommendation_score(app_ir: AppIR, blockers: list[str]) -> int:
    score = 0
    if app_ir.models:
        score += min(20, len(app_ir.models) * 6 + 8)
    if app_ir.repositories:
        score += min(18, len(app_ir.repositories) * 8)
    if app_ir.api_endpoints:
        score += min(16, len(app_ir.api_endpoints) * 6 + 4)
    if app_ir.business_rules or app_ir.business_logic_items:
        score += min(18, len(app_ir.business_logic_items or app_ir.business_rules) * 5 + 8)
    if app_ir.use_cases:
        score += min(14, len(app_ir.use_cases) * 7)
    if app_ir.storage:
        score += 6
    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    helper_count = len([screen for screen in app_ir.screens if screen.role != ScreenRole.screen])
    if real_screens and not (app_ir.repositories or app_ir.api_endpoints or app_ir.business_logic_items or app_ir.models):
        score -= min(22, len(real_screens) * 5)
    if helper_count > len(real_screens) and app_ir.business_logic_items:
        score += 4
    score -= min(25, len(blockers) * 5)
    score -= min(18, len(app_ir.platform_features) * 4 + len(app_ir.auth) * 6)
    if app_ir.detected_source_type.value != "android":
        score -= 10
    return max(0, min(100, score))


def _recommendation_level(score: int) -> str:
    if score <= 30:
        return "not recommended"
    if score <= 60:
        return "optional"
    if score <= 80:
        return "recommended"
    return "strongly recommended"


def _estimated_effort(score: int, blockers: list[str], app_ir: AppIR) -> str:
    if score <= 30:
        return "low value; avoid KMP for now"
    if blockers or app_ir.storage:
        return "medium to high"
    if score >= 81:
        return "medium"
    return "low to medium"


def _step_plan(app_ir: AppIR, score: int) -> list[str]:
    if score <= 30:
        return ["Keep the app native for now.", "Revisit KMP after more reusable Kotlin business logic exists."]
    steps = ["Move pure data models into commonMain first."]
    if app_ir.business_logic_items or app_ir.use_cases:
        steps.append("Move validation/use-case functions into commonMain and add common unit tests.")
    if app_ir.repositories:
        steps.append("Introduce repository interfaces in commonMain and keep platform implementations in androidMain/iosMain.")
    if app_ir.api_endpoints:
        steps.append("Move DTOs and API contracts into commonMain; keep concrete HTTP configuration platform-aware.")
    if app_ir.storage:
        steps.append("Keep Room/CoreData/SwiftData implementations platform-specific behind common interfaces.")
    steps.append("Integrate the shared module into the native SwiftUI/Compose shell after tests pass.")
    return steps


def _explanation_for_score(score: int) -> str:
    if score <= 30:
        return "KMP not needed for this app right now."
    if score <= 60:
        return "KMP is optional for this app."
    if score <= 80:
        return "KMP is recommended because reusable Kotlin logic was detected."
    return "KMP is strongly recommended because the source has substantial reusable Kotlin layers."
