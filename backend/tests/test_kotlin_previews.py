from pathlib import Path

from app.generators.kotlin_compose_generator import generate_kotlin_compose_app
from app.schemas.app_ir import AppIR, DetectedSourceType, Screen, ScreenType


def test_kotlin_generator_writes_theme_and_previews(tmp_path: Path) -> None:
    app_ir = AppIR(
        app_name="ComposeDemo",
        detected_source_type=DetectedSourceType.android,
        screens=[Screen(name="LoginScreen", type=ScreenType.login)],
    )

    manifest = generate_kotlin_compose_app(app_ir, tmp_path)
    package_dir = tmp_path / "kotlin_compose_app" / "app" / "src" / "main" / "java" / "com" / "portpilot" / "generated"
    screen = package_dir / "screens" / "LoginScreen.kt"

    assert (package_dir / "ui" / "Theme.kt").exists()
    assert (package_dir / "repositories" / "AppRepository.kt").exists()
    assert (package_dir / "viewmodels" / "LoginScreenViewModel.kt").exists()
    assert "@Preview" in screen.read_text(encoding="utf-8")
    assert "Theme.kt" in [Path(file.path).name for file in manifest.files]
