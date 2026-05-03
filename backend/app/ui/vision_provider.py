from abc import ABC, abstractmethod
from pathlib import Path

from app.schemas.ui_map import ScreenshotUIMap
from app.ui.ui_parity_models import ScreenVisionMap, VisionUIComponent


class VisionProvider(ABC):
    @abstractmethod
    def analyze(self, screenshot_path: str, lightweight_map: ScreenshotUIMap) -> ScreenVisionMap:
        raise NotImplementedError


def fallback_vision_map(lightweight_map: ScreenshotUIMap, reason: str = "AI vision disabled or unavailable.") -> ScreenVisionMap:
    return ScreenVisionMap(
        screenshot_path=lightweight_map.screenshot_path,
        screen_name_guess=lightweight_map.inferred_screen_name,
        screen_type=lightweight_map.inferred_screen_type,
        extracted_text=lightweight_map.detected_text,
        ui_components=[
            VisionUIComponent(
                type=component.type.value if hasattr(component.type, "value") else str(component.type),
                label=component.label,
                role=component.position_hint,
                relative_position=component.position_hint,
                style_hint=component.style_hint,
                confidence=component.confidence,
            )
            for component in lightweight_map.inferred_components
        ],
        layout_description=f"Fallback lightweight analysis for {Path(lightweight_map.screenshot_path).name}.",
        colors=lightweight_map.dominant_colors,
        typography_hints=["system typography"],
        spacing_hints=["estimated from template"],
        navigation_hints=["navigation inferred from source and filename"],
        user_actions=_actions_for_type(lightweight_map.inferred_screen_type),
        confidence=min(lightweight_map.confidence, 0.65),
        limitations=[reason, *lightweight_map.notes],
    )


def _actions_for_type(screen_type: str) -> list[str]:
    if screen_type == "login":
        return ["enter credentials", "submit sign in"]
    if screen_type in {"list", "dashboard"}:
        return ["scan list", "open detail"]
    if screen_type == "form":
        return ["enter values", "save form"]
    if screen_type in {"profile", "settings"}:
        return ["review profile", "change settings"]
    return ["review generated screen"]
