from app.schemas.app_ir import AppIR, ScreenRole


def recommend_native_strategy(app_ir: AppIR, target_type: str) -> tuple[str, list[str], float]:
    rationale: list[str] = []
    confidence = 0.55

    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    simple_screen_count = len(real_screens) <= 8
    has_api = bool(app_ir.api_endpoints)
    has_risky_features = bool(app_ir.platform_features or app_ir.auth)

    if target_type in {"android_to_swiftui", "ios_swiftui", "flutter_to_swiftui", "flutter_to_ios", "hybrid_swiftui_kmp"}:
        strategy = "Generate a SwiftUI starter app with typed models, service stubs, and navigation scaffolding."
        if target_type == "hybrid_swiftui_kmp":
            strategy = "Generate a SwiftUI starter app plus a KMP shared-module scaffold for reusable Kotlin logic."
    elif target_type in {"ios_to_compose", "android_kotlin", "flutter_to_compose", "flutter_to_android"}:
        strategy = "Generate a Kotlin/Jetpack Compose starter app with typed models, service stubs, and navigation scaffolding."
    elif target_type in {"kmp_helper_only", "kmp_helper"}:
        strategy = "Generate KMP advisory reports only; do not generate a converted app scaffold."
    else:
        strategy = "Manual migration assessment required."

    if simple_screen_count:
        rationale.append("Detected app shape is within MVP complexity for screen and navigation scaffolding.")
        confidence += 0.15
    else:
        rationale.append("Screen count is above the comfortable MVP range; review generated navigation carefully.")
        confidence -= 0.1

    if has_api:
        rationale.append("API usage detected, so generated service stubs can preserve integration boundaries.")
        confidence += 0.08

    if has_risky_features:
        rationale.append("Platform-specific features or auth SDKs require human implementation review.")
        confidence -= 0.18

    if app_ir.detected_source_type.value == "flutter":
        rationale.append("Flutter to native migration is a guided rewrite, not direct source conversion.")
        confidence -= 0.08

    return strategy, rationale, max(0.1, min(0.9, confidence))
