from pathlib import Path

import pytest

from app.planners.migration_planner import create_migration_plan
from app.schemas.app_ir import AppIR, DetectedSourceType, Screen, ScreenType
from app.schemas.job import MigrationTarget
from app.schemas.ui_map import ScreenshotUIMap
from app.ui import screenshot_analyzer
from app.ui.screenshot_analyzer import analyze_screenshots
from app.core.config import Settings


def test_screenshot_analyzer_uses_mock_image_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        screenshot_analyzer,
        "_inspect_image",
        lambda path: {
            "pillow_available": True,
            "image_loaded": True,
            "width": 1080,
            "height": 1920,
            "orientation": "portrait",
            "dominant_colors": ["#ffffff", "#222222"],
            "file_metadata": {"filename": Path(path).name, "extension": ".png"},
            "visual_hints": {"top_bar_likely": True, "list_bands_likely": False},
        },
    )

    result = analyze_screenshots(["login_screen.png"])

    assert result[0].width == 1080
    assert result[0].height == 1920
    assert result[0].orientation == "portrait"
    assert result[0].dominant_colors == ["#ffffff", "#222222"]
    assert result[0].inferred_screen_type == "login"
    assert result[0].confidence > 0.5


def test_screenshot_analyzer_falls_back_when_pillow_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        screenshot_analyzer,
        "_inspect_image",
        lambda path: {
            "pillow_available": False,
            "image_loaded": False,
            "width": None,
            "height": None,
            "orientation": "unknown",
            "dominant_colors": [],
            "file_metadata": {"filename": Path(path).name, "extension": ".png"},
            "visual_hints": {},
        },
    )

    result = analyze_screenshots(["settings.png"])

    assert result[0].orientation == "unknown"
    assert result[0].inferred_screen_type == "settings"
    assert "Pillow is not installed" in " ".join(result[0].notes)


def test_planner_warns_when_screenshots_exceed_detected_screens() -> None:
    app_ir = AppIR(
        app_name="Sample",
        detected_source_type=DetectedSourceType.android,
        screens=[Screen(name="LoginScreen", type=ScreenType.login, source_files=["Main.kt"])],
    )
    ui_maps = [
        ScreenshotUIMap(screenshot_path="login.png", inferred_screen_name="Login", inferred_screen_type="login", confidence=0.7),
        ScreenshotUIMap(screenshot_path="list.png", inferred_screen_name="List", inferred_screen_type="list", confidence=0.7),
    ]

    plan = create_migration_plan(app_ir, MigrationTarget.ios_swiftui, ui_maps=ui_maps)

    assert "Screenshots indicate additional UI screens not found in source analysis." in app_ir.risk_items
    assert "Screenshots indicate additional UI screens not found in source analysis." in plan.human_intervention_items
    assert any("screenshot/source mismatch" in item.lower() for item in plan.human_intervention_items)


def test_vision_disabled_fallback_works() -> None:
    ui_maps = [ScreenshotUIMap(screenshot_path="login.png", inferred_screen_name="Login", inferred_screen_type="login", confidence=0.7)]

    result = screenshot_analyzer.analyze_screenshot_vision(["login.png"], ui_maps, Settings(ai_mode="off", enable_ai_vision=False))

    assert result[0].screen_type == "login"
    assert result[0].limitations


def test_invalid_vision_provider_falls_back_without_key_exposure(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenVisionProvider:
        def __init__(self, *args, **kwargs):
            pass

        def analyze(self, screenshot_path, lightweight_map):
            raise RuntimeError("secret-key-value should not leak")

    monkeypatch.setattr(screenshot_analyzer, "GeminiVisionProvider", BrokenVisionProvider)
    ui_maps = [ScreenshotUIMap(screenshot_path="login.png", inferred_screen_name="Login", inferred_screen_type="login", confidence=0.7)]

    result = screenshot_analyzer.analyze_screenshot_vision(
        ["login.png"],
        ui_maps,
        Settings(ai_mode="off", enable_ai_vision=True, gemini_api_key="secret-key-value"),
    )

    assert result[0].screen_type == "login"
    assert "secret-key-value" not in " ".join(result[0].limitations)
