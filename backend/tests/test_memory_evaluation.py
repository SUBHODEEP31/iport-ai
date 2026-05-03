from pathlib import Path

from app.evaluation.hallucination_guard import run_hallucination_guard
from app.evaluation.quality_scorer import score_migration_quality
from app.memory.migration_memory import MigrationMemoryPattern
from app.memory.pattern_store import PatternStore
from app.memory.retrieval import retrieve_similar_patterns
from app.schemas.app_ir import ApiEndpoint, AppIR, DataModel, DetectedSourceType, Screen, ScreenType
from app.schemas.migration_plan import KMPPlan, MigrationPlan
from app.schemas.reports import GeneratedFile, GeneratedRepoManifest, ParityReport


def test_memory_save_load_and_retrieval(tmp_path: Path) -> None:
    store = PatternStore(tmp_path)
    pattern = MigrationMemoryPattern(
        pattern_id="p1",
        source_framework="android",
        target_framework="ios_swiftui",
        dependencies=["retrofit"],
        screens_detected=["login", "list"],
        kmp_candidates=["API clients and DTO mapping"],
        generated_files=["LoginScreen.swift"],
        build_status="structural_only",
        human_intervention_items=["Review auth setup."],
        notes="retrofit auth viewmodel",
    )
    store.add(pattern)
    app_ir = AppIR(
        app_name="Demo",
        detected_source_type=DetectedSourceType.android,
        dependencies=[{"name": "retrofit"}],
        screens=[Screen(name="LoginScreen", type=ScreenType.login)],
        state_management=["viewmodel"],
    )

    loaded = store.load()
    retrieved = retrieve_similar_patterns(tmp_path, app_ir, "ios_swiftui")

    assert loaded[0].pattern_id == "p1"
    assert retrieved.patterns
    assert retrieved.patterns[0].similarity_score > 0


def test_hallucination_guard_flags_unsupported_generated_items() -> None:
    app_ir = AppIR(
        app_name="Demo",
        detected_source_type=DetectedSourceType.android,
        screens=[Screen(name="LoginScreen", type=ScreenType.login)],
        models=[DataModel(name="User", fields=["id"])],
        platform_features=["camera"],
    )
    plan = MigrationPlan(
        source_type="android",
        target_type="ios_swiftui",
        recommended_strategy="Generate SwiftUI.",
        unsupported_features=[],
        human_intervention_items=[],
    )
    manifest = GeneratedRepoManifest(
        generator="test",
        target_type="ios_swiftui",
        files=[
            GeneratedFile(path="generated/swiftui_app/Screens/LoginScreen.swift", purpose="known"),
            GeneratedFile(path="generated/swiftui_app/Screens/MadeUpScreen.swift", purpose="unknown"),
            GeneratedFile(path="generated/swiftui_app/Models/FakeModel.swift", purpose="unknown"),
        ],
    )

    report = run_hallucination_guard(app_ir, plan, [manifest])

    assert report.hallucination_risk_score > 0
    assert any(item.name == "MadeUpScreen.swift" for item in report.risk_items)
    assert any(item.item_type == "unsupported_feature" for item in report.risk_items)


def test_quality_score_is_created() -> None:
    app_ir = AppIR(
        app_name="Demo",
        detected_source_type=DetectedSourceType.android,
        screens=[Screen(name="LoginScreen", type=ScreenType.login)],
        models=[DataModel(name="User", fields=["id"])],
        api_endpoints=[ApiEndpoint(method="GET", path="/users")],
    )
    plan = MigrationPlan(
        source_type="android",
        target_type="ios_swiftui",
        recommended_strategy="Generate SwiftUI.",
        kmp_plan=KMPPlan(reusable_modules=["API clients and DTO mapping"], keep_native_modules=["native UI"], explanation="Share pure network code."),
        human_intervention_items=["Review auth."],
    )
    manifest = GeneratedRepoManifest(
        generator="test",
        target_type="ios_swiftui",
        files=[
            GeneratedFile(path="generated/swiftui_app/Screens/LoginScreen.swift", purpose="screen"),
            GeneratedFile(path="generated/swiftui_app/Models/User.swift", purpose="model"),
            GeneratedFile(path="generated/swiftui_app/Services/APIService.swift", purpose="api"),
        ],
    )
    parity = ParityReport(screen_coverage=1, model_coverage=1, api_stub_coverage=1, navigation_coverage=1, manual_risk_score=0.1)
    guard = run_hallucination_guard(app_ir, plan, [manifest])

    score = score_migration_quality(app_ir, plan, [manifest], parity, guard)

    assert score.overall_score > 0
    assert score.human_intervention_count == 1
