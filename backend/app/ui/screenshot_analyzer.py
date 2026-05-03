from pathlib import Path
from statistics import mean
from typing import Any

from app.schemas.app_ir import ScreenType, UIComponent, UIComponentType
from app.schemas.ui_map import ScreenshotUIMap
from app.ui.gemini_vision_provider import GeminiVisionProvider
from app.ui.openrouter_vision_provider import OpenRouterVisionProvider
from app.ui.ocr_provider import NoopOCRProvider, OCRProvider
from app.ui.ui_parity_models import ScreenVisionMap
from app.ui.ui_component_map import components_for_screen_type
from app.ui.vision_provider import fallback_vision_map


def analyze_screenshots(paths: list[str], ocr_provider: OCRProvider | None = None) -> list[ScreenshotUIMap]:
    provider = ocr_provider or NoopOCRProvider()
    maps: list[ScreenshotUIMap] = []
    for value in paths:
        path = Path(value)
        name = path.stem
        image_meta = _inspect_image(path)
        detected_text = provider.extract_text(value)
        screen_type = _infer_screen_type(name, detected_text, image_meta)
        components = _infer_components(screen_type, image_meta, detected_text)
        confidence = _confidence(screen_type, image_meta, detected_text, components)
        notes = [
            "Visual analysis is lightweight in MVP; OCR can be enabled later.",
        ]
        if not image_meta["pillow_available"]:
            notes.append("Pillow is not installed; using filename-only screenshot analysis.")
        elif not image_meta["image_loaded"]:
            notes.append("Image file could not be opened; using filename and path metadata only.")

        maps.append(
            ScreenshotUIMap(
                screenshot_path=value,
                inferred_screen_name=name.replace("_", " ").replace("-", " ").title(),
                width=image_meta["width"],
                height=image_meta["height"],
                orientation=image_meta["orientation"],
                dominant_colors=image_meta["dominant_colors"],
                detected_text=detected_text,
                inferred_screen_type=screen_type.value,
                inferred_components=components,
                components=components,
                confidence=confidence,
                file_metadata=image_meta["file_metadata"],
                notes=notes,
            )
        )
    return maps


def analyze_screenshot_vision(
    paths: list[str],
    lightweight_maps: list[ScreenshotUIMap],
    settings,
) -> list[ScreenVisionMap]:
    if not paths:
        return []
    providers = []
    if getattr(settings, "enable_ai_vision", False):
        try:
            providers.append(GeminiVisionProvider(settings.gemini_api_key, settings.gemini_model))
        except ValueError:
            pass
        try:
            providers.append(
                OpenRouterVisionProvider(
                    settings.openrouter_api_key,
                    settings.openrouter_model,
                    settings.openrouter_base_url,
                    settings.openrouter_site_url,
                    settings.openrouter_app_name,
                )
            )
        except ValueError:
            pass

    vision_maps: list[ScreenVisionMap] = []
    for lightweight_map in lightweight_maps:
        analyzed: ScreenVisionMap | None = None
        for provider in providers:
            try:
                analyzed = provider.analyze(lightweight_map.screenshot_path, lightweight_map)
                break
            except Exception:
                analyzed = None
        vision_maps.append(analyzed or fallback_vision_map(lightweight_map))
    return vision_maps


def _inspect_image(path: Path) -> dict[str, Any]:
    metadata: dict[str, str | int | float | None] = {
        "filename": path.name,
        "extension": path.suffix.lower(),
        "exists": str(path.exists()).lower(),
        "size_bytes": path.stat().st_size if path.exists() and path.is_file() else None,
    }
    base = {
        "pillow_available": False,
        "image_loaded": False,
        "width": None,
        "height": None,
        "orientation": "unknown",
        "dominant_colors": [],
        "file_metadata": metadata,
        "visual_hints": {},
    }
    try:
        from PIL import Image, ImageStat
    except ModuleNotFoundError:
        return base

    base["pillow_available"] = True
    if not path.exists() or not path.is_file():
        return base

    try:
        with Image.open(path) as image:
            image.load()
            width, height = image.size
            rgb = image.convert("RGB")
            base.update(
                {
                    "image_loaded": True,
                    "width": width,
                    "height": height,
                    "orientation": _orientation(width, height),
                    "dominant_colors": _dominant_colors(rgb),
                    "file_metadata": {
                        **metadata,
                        "format": image.format,
                        "mode": image.mode,
                        "aspect_ratio": round(width / height, 4) if height else None,
                    },
                    "visual_hints": _visual_hints(rgb, ImageStat),
                }
            )
    except Exception:
        return base
    return base


def _orientation(width: int | None, height: int | None) -> str:
    if not width or not height:
        return "unknown"
    ratio = width / height
    if ratio > 1.15:
        return "landscape"
    if ratio < 0.87:
        return "portrait"
    return "square"


def _dominant_colors(image) -> list[str]:
    small = image.resize((64, 64))
    colors = small.quantize(colors=5, method=0).convert("RGB").getcolors(maxcolors=4096) or []
    ordered = sorted(colors, key=lambda item: item[0], reverse=True)
    return [_hex(color) for _count, color in ordered[:5]]


def _visual_hints(image, image_stat_module) -> dict[str, bool | float]:
    width, height = image.size
    grayscale = image.convert("L")
    sample_rows = min(height, 80)
    row_brightness = []
    for y in range(sample_rows):
        row = grayscale.crop((0, y, width, y + 1))
        row_brightness.append(image_stat_module.Stat(row).mean[0])
    horizontal_edges = sum(1 for first, second in zip(row_brightness, row_brightness[1:]) if abs(first - second) > 18)
    top = image.crop((0, 0, width, max(1, int(height * 0.12))))
    full_mean = mean(image_stat_module.Stat(image).mean)
    top_mean = mean(image_stat_module.Stat(top).mean)
    return {
        "top_bar_likely": abs(top_mean - full_mean) > 18,
        "list_bands_likely": horizontal_edges >= 5,
        "bright_ui": full_mean > 170,
        "high_color_variety": len(image.resize((32, 32)).getcolors(maxcolors=2048) or []) > 64,
    }


def _infer_screen_type(name: str, detected_text: list[str], image_meta: dict[str, Any]) -> ScreenType:
    text_blob = " ".join([name, *detected_text]).lower()
    markers = {
        ScreenType.login: ["login", "sign in", "signin", "password", "email"],
        ScreenType.onboarding: ["onboard", "welcome", "intro", "get started"],
        ScreenType.dashboard: ["dashboard", "home", "overview", "summary"],
        ScreenType.list: ["list", "items", "feed", "results"],
        ScreenType.detail: ["detail", "details", "product", "article"],
        ScreenType.form: ["form", "submit", "edit", "create", "input"],
        ScreenType.profile: ["profile", "account", "user"],
        ScreenType.settings: ["setting", "settings", "preferences"],
    }
    for screen_type, values in markers.items():
        if any(marker in text_blob for marker in values):
            return screen_type

    hints = image_meta.get("visual_hints", {})
    if hints.get("list_bands_likely"):
        return ScreenType.list
    if image_meta.get("orientation") == "portrait" and hints.get("top_bar_likely"):
        return ScreenType.dashboard
    return ScreenType.unknown


def _infer_components(screen_type: ScreenType, image_meta: dict[str, Any], detected_text: list[str]) -> list[UIComponent]:
    components = components_for_screen_type(screen_type)
    hints = image_meta.get("visual_hints", {})
    if hints.get("top_bar_likely") and not any(component.type == UIComponentType.navbar for component in components):
        components.append(UIComponent(type=UIComponentType.navbar, confidence=0.35, position_hint="top"))
    if hints.get("list_bands_likely") and not any(component.type == UIComponentType.list for component in components):
        components.append(UIComponent(type=UIComponentType.list, confidence=0.38))
    if detected_text and not any(component.type == UIComponentType.text for component in components):
        components.append(UIComponent(type=UIComponentType.text, confidence=0.35))
    return components


def _confidence(screen_type: ScreenType, image_meta: dict[str, Any], detected_text: list[str], components: list[UIComponent]) -> float:
    score = 0.25
    if screen_type != ScreenType.unknown:
        score += 0.25
    if image_meta["image_loaded"]:
        score += 0.2
    if image_meta["dominant_colors"]:
        score += 0.08
    if detected_text:
        score += 0.12
    if components and components[0].type != UIComponentType.unknown:
        score += 0.1
    return min(round(score, 2), 0.9)


def _hex(color: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*color)
