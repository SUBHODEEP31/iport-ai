from app.schemas.ui_map import ScreenshotUIMap
from app.ui.ui_parity_models import DesignTokens, ScreenVisionMap


def extract_design_tokens(ui_maps: list[ScreenshotUIMap], vision_maps: list[ScreenVisionMap] | None = None) -> DesignTokens:
    colors = [color for ui_map in ui_maps for color in ui_map.dominant_colors]
    vision_colors = [color for vision in (vision_maps or []) for color in vision.colors]
    all_colors = [color for color in [*vision_colors, *colors] if isinstance(color, str) and color.startswith("#")]
    primary = all_colors[0] if all_colors else "#0f766e"
    background = all_colors[1] if len(all_colors) > 1 else "#f8fafc"
    confidence = 0.45
    if colors:
        confidence += 0.15
    if vision_maps:
        confidence += 0.2
    spacing = "compact" if any("compact" in " ".join(vision.spacing_hints).lower() for vision in (vision_maps or [])) else "comfortable"
    radius = "rounded" if any("round" in component.style_hint.lower() for vision in (vision_maps or []) for component in vision.ui_components if component.style_hint) else "medium"
    nav = "tabs" if any(component.type == "tabbar" for vision in (vision_maps or []) for component in vision.ui_components) else "stack"
    return DesignTokens(
        primary_color=primary,
        background_color=background,
        text_color="#111827",
        corner_radius_style=radius,
        spacing_style=spacing,
        button_style="filled",
        card_style="soft",
        navigation_style=nav,
        typography_scale="system",
        confidence=min(round(confidence, 2), 0.9),
    )
