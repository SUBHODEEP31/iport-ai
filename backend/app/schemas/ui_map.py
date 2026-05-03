from pydantic import BaseModel, Field

from app.schemas.app_ir import UIComponent


class ScreenshotUIMap(BaseModel):
    screenshot_path: str
    inferred_screen_name: str
    width: int | None = None
    height: int | None = None
    orientation: str = "unknown"
    dominant_colors: list[str] = Field(default_factory=list)
    detected_text: list[str] = Field(default_factory=list)
    inferred_screen_type: str = "unknown"
    inferred_components: list[UIComponent] = Field(default_factory=list)
    components: list[UIComponent] = Field(default_factory=list)
    confidence: float = Field(default=0.35, ge=0.0, le=1.0)
    file_metadata: dict[str, str | int | float | None] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)
