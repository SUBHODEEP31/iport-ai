from pathlib import Path

from app.analyzers.android_analyzer import analyze_android_repo
from app.core.config import Settings
from app.evaluation.hallucination_guard import run_hallucination_guard
from app.evaluation.quality_scorer import score_migration_quality
from app.generators.swiftui_generator import generate_swiftui_app
from app.schemas.reports import GeneratedFile, GeneratedRepoManifest, ParityReport
from app.schemas.app_ir import AppIR, DetectedSourceType, Screen, ScreenRole, ScreenType
from app.schemas.build_verification import ToolchainStatus
from app.schemas.migration_plan import MigrationPlan
from app.ui.ui_parity_engine import build_ui_parity_report
from app.verifier import build_verifier
from app.verifier.build_verifier import verify_generated_outputs


def _write_inventory_source(root: Path) -> None:
    data_dir = root / "app" / "src" / "main" / "java" / "com" / "example" / "inventory" / "data"
    ui_dir = root / "app" / "src" / "main" / "java" / "com" / "example" / "inventory" / "ui"
    data_dir.mkdir(parents=True)
    (ui_dir / "home").mkdir(parents=True)
    (ui_dir / "item").mkdir(parents=True)
    (ui_dir / "navigation").mkdir(parents=True)
    (ui_dir / "theme").mkdir(parents=True)
    data_dir.joinpath("Item.kt").write_text(
        """
        package com.example.inventory.data
        import androidx.room.Entity
        import androidx.room.PrimaryKey

        @Entity(tableName = "items")
        data class Item(
            @PrimaryKey(autoGenerate = true)
            val id: Int = 0,
            val name: String,
            val price: Double,
            val quantity: Int
        )
        """,
        encoding="utf-8",
    )
    ui_dir.joinpath("home", "HomeScreen.kt").write_text(
        """
        package com.example.inventory.ui.home
        object HomeDestination { val route = "home" }
        @Composable fun HomeScreen() { HomeBody(); InventoryTopAppBar() }
        @Composable private fun HomeBody() { LazyColumn { } }
        @Preview @Composable fun HomeBodyPreview() { HomeBody() }
        @Composable fun InventoryTopAppBar() { TopAppBar(title = { Text("Inventory") }) }
        """,
        encoding="utf-8",
    )
    ui_dir.joinpath("item", "ItemEntryScreen.kt").write_text(
        """
        package com.example.inventory.ui.item
        object ItemEntryDestination { val route = "item_entry" }
        @Composable fun ItemEntryScreen() { ItemInputForm() }
        @Composable fun ItemInputForm() { OutlinedTextField(value = "", onValueChange = {}) }
        @Preview @Composable fun ItemEntryScreenPreview() { ItemEntryScreen() }
        """,
        encoding="utf-8",
    )
    ui_dir.joinpath("item", "ItemDetailsScreen.kt").write_text(
        """
        package com.example.inventory.ui.item
        object ItemDetailsDestination {
            val route = "item_details"
            const val itemIdArg = "itemId"
            val routeWithArgs = "$route/{$itemIdArg}"
        }
        @Composable fun ItemDetailsScreen() { Text("Details") }
        """,
        encoding="utf-8",
    )
    ui_dir.joinpath("item", "ItemEditScreen.kt").write_text(
        """
        package com.example.inventory.ui.item
        object ItemEditDestination {
            val route = "item_edit"
            const val itemIdArg = "itemId"
            val routeWithArgs = "$route/{$itemIdArg}"
        }
        @Composable fun ItemEditScreen() { ItemInputForm() }
        @Preview @Composable fun ItemEditScreenPreview() { ItemEditScreen() }
        """,
        encoding="utf-8",
    )
    ui_dir.joinpath("navigation", "InventoryNavGraph.kt").write_text(
        """
        package com.example.inventory.ui.navigation
        @Composable
        fun InventoryNavHost() {
            NavHost(navController, startDestination = HomeDestination.route) {
                composable(route = HomeDestination.route) { HomeScreen() }
                composable(route = ItemEntryDestination.route) { ItemEntryScreen() }
                composable(route = ItemDetailsDestination.routeWithArgs) { ItemDetailsScreen() }
                composable(route = ItemEditDestination.routeWithArgs) { ItemEditScreen() }
            }
        }
        """,
        encoding="utf-8",
    )
    ui_dir.joinpath("theme", "Theme.kt").write_text(
        """
        package com.example.inventory.ui.theme
        @Composable fun InventoryTheme(content: @Composable () -> Unit) { content() }
        """,
        encoding="utf-8",
    )


def test_inventory_analyzer_roles_and_item_model(tmp_path: Path) -> None:
    _write_inventory_source(tmp_path)

    app_ir = analyze_android_repo(tmp_path)

    roles = {screen.name: screen.role for screen in app_ir.screens}
    assert roles["HomeScreen"] == ScreenRole.screen
    assert roles["ItemEntryScreen"] == ScreenRole.screen
    assert roles["ItemDetailsScreen"] == ScreenRole.screen
    assert roles["ItemEditScreen"] == ScreenRole.screen
    assert roles["HomeBodyPreview"] == ScreenRole.preview
    assert roles["ItemEntryScreenPreview"] == ScreenRole.preview
    assert roles["InventoryTheme"] == ScreenRole.theme
    assert roles["InventoryTopAppBar"] == ScreenRole.component
    assert roles["ItemInputForm"] == ScreenRole.component

    item = next(model for model in app_ir.models if model.name == "Item")
    assert item.fields == ["id", "name", "price", "quantity"]
    assert [(field.name, field.swift_type) for field in item.typed_fields] == [
        ("id", "Int"),
        ("name", "String"),
        ("price", "Double"),
        ("quantity", "Int"),
    ]
    assert app_ir.source_grounded_translation is True
    home_body_tree = next(tree for tree in app_ir.compose_ui_tree if tree.function_name == "HomeBody")
    assert any(node.type == "LazyColumn" for node in home_body_tree.root.children)
    entry_tree = next(tree for tree in app_ir.compose_ui_tree if tree.function_name == "ItemInputForm")
    assert any(node.type == "OutlinedTextField" for node in entry_tree.root.children)
    nav_tree = next(tree for tree in app_ir.compose_ui_tree if tree.function_name == "InventoryNavHost")
    assert any(node.type == "NavHost" for node in nav_tree.root.children)


def test_inventory_swiftui_generation_is_functional_and_scoped(tmp_path: Path) -> None:
    _write_inventory_source(tmp_path / "source")
    app_ir = analyze_android_repo(tmp_path / "source")

    generate_swiftui_app(app_ir, tmp_path / "generated")
    root = tmp_path / "generated" / "swiftui_app"

    screen_names = {path.name for path in (root / "Screens").glob("*.swift")}
    assert {"HomeScreen.swift", "ItemDetailsScreen.swift", "ItemEntryScreen.swift", "ItemEditScreen.swift"} <= screen_names
    assert "HomeBodyPreview.swift" not in screen_names
    assert "InventoryTopAppBar.swift" not in screen_names
    assert "InventoryTheme.swift" not in screen_names
    assert not (root / "Services" / "APIService.swift").exists()
    for path in root.rglob("*.swift"):
        content = path.read_text(encoding="utf-8")
        assert content.startswith("// Generated from:"), path.name
        assert "// Evidence:" in content
        assert "// Confidence:" in content
        assert "Generated screen scaffold" not in content
        assert "Review source UI and replace placeholders" not in content

    item_model = (root / "Models" / "Item.swift").read_text(encoding="utf-8")
    assert "struct Item: Identifiable, Codable" in item_model
    assert "var id: Int = 0" in item_model
    assert item_model.count("var id") == 1
    assert "var name: String" in item_model
    assert "var price: Double" in item_model
    assert "var quantity: Int" in item_model

    assert "HomeScreen()" in (root / "ContentView.swift").read_text(encoding="utf-8")
    home = (root / "Screens" / "HomeScreen.swift").read_text(encoding="utf-8")
    assert "List" in home
    assert "NavigationLink" in home
    entry = (root / "Screens" / "ItemEntryScreen.swift").read_text(encoding="utf-8")
    assert "Form" in entry
    assert "TextField(\"Name\"" in entry
    assert "TextField(\"Price\"" in entry
    assert "TextField(\"Quantity\"" in entry


def test_ui_parity_is_capped_without_screenshot_evidence() -> None:
    app_ir = AppIR(
        app_name="Inventory",
        detected_source_type=DetectedSourceType.android,
        screens=[Screen(name="HomeScreen", type=ScreenType.list, role=ScreenRole.screen)],
    )

    report = build_ui_parity_report(app_ir, [])

    assert report.estimate_basis == "source-code-based UI approximation"
    assert report.estimated_ui_similarity <= 0.45


def test_build_verifier_fails_duplicate_swift_properties(monkeypatch, tmp_path: Path) -> None:
    app_dir = tmp_path / "generated" / "swiftui_app"
    (app_dir / "Screens").mkdir(parents=True)
    (app_dir / "Components").mkdir(parents=True)
    (app_dir / "Models").mkdir(parents=True)
    (app_dir / "PortPilotGeneratedApp.swift").write_text("import SwiftUI\n@main struct AppMain: App { var body: some Scene { WindowGroup { ContentView() } } }\n", encoding="utf-8")
    (app_dir / "ContentView.swift").write_text("import SwiftUI\nstruct ContentView: View { var body: some View { NavigationStack { HomeScreen() } } }\n#Preview { ContentView() }\n", encoding="utf-8")
    (app_dir / "AppTheme.swift").write_text("import SwiftUI\nenum AppTheme { static let cornerRadius: CGFloat = 8; static let primaryColor = Color.teal }\n", encoding="utf-8")
    (app_dir / "PreviewData.swift").write_text("import Foundation\nenum PreviewData {}\n", encoding="utf-8")
    (app_dir / "PREVIEW_GUIDE.md").write_text("# Guide\n", encoding="utf-8")
    (app_dir / "generated_repo_manifest.json").write_text("{}", encoding="utf-8")
    for name in ["PrimaryButton", "AppCard", "AppTextField", "EmptyStateView"]:
        (app_dir / "Components" / f"{name}.swift").write_text(f"import SwiftUI\nstruct {name}: View {{ var body: some View {{ Text(\"{name}\") }} }}\n", encoding="utf-8")
    (app_dir / "Screens" / "HomeScreen.swift").write_text("import SwiftUI\nstruct HomeScreen: View { var body: some View { Text(\"Home\") } }\n#Preview { HomeScreen() }\n", encoding="utf-8")
    (app_dir / "Models" / "Item.swift").write_text("import Foundation\nstruct Item: Identifiable, Codable {\n    var id: Int = 0\n    var id: String?\n    var name: String\n}\n", encoding="utf-8")
    monkeypatch.setattr(
        build_verifier,
        "detect_toolchain",
        lambda output_dir: ToolchainStatus(os_name="linux", os_raw="Linux", is_linux=True),
    )

    report = verify_generated_outputs("job1", tmp_path, Settings(ai_mode="off", enable_build_commands=False, enable_xcode_verification=False))

    assert report.overall_status == "failed"
    assert any(check.name == "Duplicate Swift properties" and check.status == "failed" for check in report.checks)


def test_quality_score_drops_when_placeholder_screen_exists(tmp_path: Path) -> None:
    screen_path = tmp_path / "generated" / "swiftui_app" / "Screens" / "HomeScreen.swift"
    screen_path.parent.mkdir(parents=True)
    screen_path.write_text(
        'import SwiftUI\nstruct HomeScreen: View { var body: some View { Text("Generated screen scaffold") } }\n',
        encoding="utf-8",
    )
    app_ir = AppIR(
        app_name="Demo",
        detected_source_type=DetectedSourceType.android,
        screens=[Screen(name="HomeScreen", type=ScreenType.list, role=ScreenRole.screen)],
    )
    plan = MigrationPlan(source_type="android", target_type="ios_swiftui", recommended_strategy="Generate SwiftUI.")
    manifest = GeneratedRepoManifest(
        generator="test",
        target_type="ios_swiftui",
        files=[GeneratedFile(path=str(screen_path), purpose="screen")],
    )
    parity = ParityReport(screen_coverage=1, model_coverage=1, api_stub_coverage=1, navigation_coverage=1, manual_risk_score=0)
    guard = run_hallucination_guard(app_ir, plan, [manifest])

    score = score_migration_quality(app_ir, plan, [manifest], parity, guard)

    assert score.feature_coverage < 0.9
    assert score.ui_parity_estimate < 0.5
