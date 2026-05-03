from datetime import UTC, datetime

from pydantic import BaseModel, Field


class MigrationMemoryPattern(BaseModel):
    pattern_id: str
    source_framework: str
    target_framework: str
    source_type: str = ""
    target_type: str = ""
    dependencies: list[str] = Field(default_factory=list)
    screens: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)
    api_endpoints: list[str] = Field(default_factory=list)
    business_logic_items: list[str] = Field(default_factory=list)
    screens_detected: list[str] = Field(default_factory=list)
    kmp_candidates: list[str] = Field(default_factory=list)
    vision_components: list[str] = Field(default_factory=list)
    generated_files: list[str] = Field(default_factory=list)
    ui_parity_score: float = 0.0
    build_status: str = "unknown"
    repair_results: list[str] = Field(default_factory=list)
    repair_fixes: list[str] = Field(default_factory=list)
    human_intervention_items: list[str] = Field(default_factory=list)
    notes: str = ""
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class RetrievedMemoryPattern(BaseModel):
    pattern: MigrationMemoryPattern
    similarity_score: float = Field(ge=0.0, le=1.0)
    match_reasons: list[str] = Field(default_factory=list)


class MemoryRetrievalResult(BaseModel):
    patterns: list[RetrievedMemoryPattern] = Field(default_factory=list)
    query_summary: str = ""
