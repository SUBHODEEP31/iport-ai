from pathlib import Path

from app.generators.swiftui_generator import generate_swiftui_app
from app.schemas.app_ir import AppIR, DataModel, DetectedSourceType, Screen, ScreenType


def test_swiftui_generator_writes_preview_ready_files(tmp_path: Path) -> None:
    app_ir = AppIR(
        app_name="PreviewDemo",
        detected_source_type=DetectedSourceType.android,
        screens=[
            Screen(name="LoginScreen", type=ScreenType.login),
            Screen(name="ItemListScreen", type=ScreenType.list),
            Screen(name="ItemDetailScreen", type=ScreenType.detail),
            Screen(name="EditFormScreen", type=ScreenType.form),
            Screen(name="SettingsScreen", type=ScreenType.settings),
        ],
        models=[DataModel(name="User", fields=["name", "email"])],
    )

    manifest = generate_swiftui_app(app_ir, tmp_path)
    root = tmp_path / "swiftui_app"

    assert (root / "PreviewData.swift").exists()
    assert (root / "PREVIEW_GUIDE.md").exists()
    assert (root / "AppTheme.swift").exists()
    assert (root / "Components" / "PrimaryButton.swift").exists()
    assert "#Preview" in (root / "ContentView.swift").read_text(encoding="utf-8")
    for screen in app_ir.screens:
        content = (root / "Screens" / f"{screen.name}.swift").read_text(encoding="utf-8")
        assert "#Preview" in content
        assert f"{screen.name}()" in content

    preview_data = (root / "PreviewData.swift").read_text(encoding="utf-8")
    assert "sampleItems" in preview_data
    assert "sampleProfile" in preview_data
    assert "PreviewData.swift" in [Path(file.path).name for file in manifest.files]
    assert "PREVIEW_GUIDE.md" in [Path(file.path).name for file in manifest.files]
