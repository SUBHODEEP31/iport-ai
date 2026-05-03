from pydantic import BaseModel, Field


class VisionUIComponent(BaseModel):
    type: str = "unknown"
    label: str | None = None
    role: str | None = None
    relative_position: str | None = None
    style_hint: str | None = None
    confidence: float = Field(default=0.35, ge=0.0, le=1.0)


class ScreenVisionMap(BaseModel):
    screenshot_path: str
    screen_name_guess: str = "Unknown Screen"
    screen_type: str = "unknown"
    extracted_text: list[str] = Field(default_factory=list)
    ui_components: list[VisionUIComponent] = Field(default_factory=list)
    layout_description: str = ""
    colors: list[str] = Field(default_factory=list)
    typography_hints: list[str] = Field(default_factory=list)
    spacing_hints: list[str] = Field(default_factory=list)
    navigation_hints: list[str] = Field(default_factory=list)
    user_actions: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.35, ge=0.0, le=1.0)
    limitations: list[str] = Field(default_factory=list)


class DesignTokens(BaseModel):
    primary_color: str = "#0f766e"
    background_color: str = "#f8fafc"
    text_color: str = "#111827"
    corner_radius_style: str = "medium"
    spacing_style: str = "comfortable"
    button_style: str = "filled"
    card_style: str = "soft"
    navigation_style: str = "stack"
    typography_scale: str = "system"
    confidence: float = Field(default=0.45, ge=0.0, le=1.0)


class ScreenBlueprint(BaseModel):
    screen_name: str
    target_screen_file: str
    source_evidence: list[str] = Field(default_factory=list)
    component_tree: list[VisionUIComponent] = Field(default_factory=list)
    layout_strategy: str = "template"
    design_tokens_used: DesignTokens = Field(default_factory=DesignTokens)
    parity_goal: str = "Approximate simple-screen parity; not pixel-perfect."
    confidence: float = Field(default=0.45, ge=0.0, le=1.0)


class UIParityReport(BaseModel):
    estimate_basis: str = "evidence-based estimate"
    screen_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    component_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    text_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    design_token_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    estimated_ui_similarity: float = Field(default=0.0, ge=0.0, le=1.0)
    matched_components: list[str] = Field(default_factory=list)
    missing_components: list[str] = Field(default_factory=list)
    manual_polish_items: list[str] = Field(default_factory=list)
    blueprints: list[ScreenBlueprint] = Field(default_factory=list)
