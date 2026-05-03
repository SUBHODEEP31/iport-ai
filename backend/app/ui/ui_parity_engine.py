from app.schemas.app_ir import AppIR, Screen, ScreenRole
from app.schemas.ui_map import ScreenshotUIMap
from app.ui.design_token_extractor import extract_design_tokens
from app.ui.ui_parity_models import ScreenBlueprint, ScreenVisionMap, UIParityReport, VisionUIComponent


def build_ui_parity_report(
    app_ir: AppIR,
    ui_maps: list[ScreenshotUIMap],
    vision_maps: list[ScreenVisionMap] | None = None,
) -> UIParityReport:
    tokens = extract_design_tokens(ui_maps, vision_maps)
    real_screens = [screen for screen in app_ir.screens if screen.role == ScreenRole.screen]
    blueprints = [_blueprint_for_screen(screen, ui_maps, vision_maps or [], tokens) for screen in real_screens]
    if not blueprints and vision_maps:
        blueprints = [_blueprint_from_vision(vision, tokens) for vision in vision_maps]
    has_visual_evidence = bool(ui_maps or vision_maps)
    source_component_count = sum(len(vision.ui_components) for vision in (vision_maps or [])) or sum(len(ui_map.inferred_components) for ui_map in ui_maps)
    generated_component_count = sum(len(blueprint.component_tree) for blueprint in blueprints)
    screen_coverage = _ratio(len(blueprints), max(len(real_screens), len(vision_maps or [])))
    component_coverage = _ratio(min(generated_component_count, source_component_count), source_component_count)
    text_source = {text.lower() for vision in (vision_maps or []) for text in vision.extracted_text if text}
    text_coverage = 0.45 if not has_visual_evidence else (0.85 if not text_source else min(1.0, len(text_source) / max(1, len(text_source))))
    design_coverage = tokens.confidence
    estimated = round((screen_coverage * 0.35) + (component_coverage * 0.25) + (text_coverage * 0.2) + (design_coverage * 0.2), 3)
    if not has_visual_evidence:
        estimated = min(0.45, estimated)
        component_coverage = min(component_coverage, 0.45)
    missing = []
    if screen_coverage < 1:
        missing.append("Some screenshot screens do not map to detected source screens.")
    if component_coverage < 0.8:
        missing.append("Some visual components are template approximations.")
    if not has_visual_evidence:
        missing.append("No screenshots or vision maps were available; UI similarity is capped.")
    return UIParityReport(
        estimate_basis="source-code-based UI approximation" if not has_visual_evidence else "screenshot/vision-guided estimate",
        screen_coverage=round(screen_coverage, 3),
        component_coverage=round(component_coverage, 3),
        text_coverage=round(text_coverage, 3),
        design_token_coverage=round(design_coverage, 3),
        estimated_ui_similarity=min(0.9, estimated),
        matched_components=[component.type for blueprint in blueprints for component in blueprint.component_tree],
        missing_components=missing,
        manual_polish_items=[
            "Source-code-based UI approximation: no screenshots or vision maps were available." if not has_visual_evidence else "Estimated UI parity is not a pixel comparison.",
            "Review spacing, typography, and brand colors in Xcode/Android Studio.",
        ],
        blueprints=blueprints,
    )


def _blueprint_for_screen(
    screen: Screen,
    ui_maps: list[ScreenshotUIMap],
    vision_maps: list[ScreenVisionMap],
    tokens,
) -> ScreenBlueprint:
    vision = _match_vision(screen, vision_maps)
    components = vision.ui_components if vision else [
        VisionUIComponent(
            type=component.type.value if hasattr(component.type, "value") else str(component.type),
            label=component.label,
            relative_position=component.position_hint,
            style_hint=component.style_hint,
            confidence=component.confidence,
        )
        for ui_map in ui_maps
        if ui_map.inferred_screen_type == screen.type.value
        for component in ui_map.inferred_components
    ]
    if not components:
        components = [VisionUIComponent(type=screen.type.value, label=screen.name, role="screen template", confidence=0.45)]
    evidence = [f"AppIR screen:{screen.name}"]
    if vision:
        evidence.append(f"screenshot:{vision.screenshot_path}")
    return ScreenBlueprint(
        screen_name=screen.name,
        target_screen_file=f"Screens/{screen.name}.swift",
        source_evidence=evidence,
        component_tree=components,
        layout_strategy="vision-guided template" if vision else "AppIR screen-type template",
        design_tokens_used=tokens,
        confidence=max([component.confidence for component in components] + [0.45]),
    )


def _blueprint_from_vision(vision: ScreenVisionMap, tokens) -> ScreenBlueprint:
    name = "".join(part.title() for part in vision.screen_name_guess.replace("-", " ").replace("_", " ").split()) or "VisionScreen"
    if not name.endswith("Screen"):
        name = f"{name}Screen"
    return ScreenBlueprint(
        screen_name=name,
        target_screen_file=f"Screens/{name}.swift",
        source_evidence=[f"screenshot:{vision.screenshot_path}"],
        component_tree=vision.ui_components,
        layout_strategy="vision-only template",
        design_tokens_used=tokens,
        confidence=vision.confidence,
    )


def _match_vision(screen: Screen, vision_maps: list[ScreenVisionMap]) -> ScreenVisionMap | None:
    for vision in vision_maps:
        if vision.screen_type == screen.type.value:
            return vision
        if screen.name.lower().replace("screen", "") in vision.screen_name_guess.lower().replace("screen", ""):
            return vision
    return None


def _ratio(value: int, total: int) -> float:
    return 1.0 if total == 0 else min(1.0, value / total)
