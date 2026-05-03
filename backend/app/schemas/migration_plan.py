from pydantic import BaseModel, Field


class KMPPlan(BaseModel):
    should_use_kmp: bool = False
    recommendation_score: int = Field(default=0, ge=0, le=100)
    recommendation_level: str = "not recommended"
    reusable_modules: list[str] = Field(default_factory=list)
    keep_native_modules: list[str] = Field(default_factory=list)
    commonMain_files: list[str] = Field(default_factory=list)
    androidMain_files: list[str] = Field(default_factory=list)
    iosMain_files: list[str] = Field(default_factory=list)
    blocking_dependencies: list[str] = Field(default_factory=list)
    estimated_effort: str = "unknown"
    step_by_step_plan: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    explanation: str = ""


class FileMapping(BaseModel):
    source: str
    target: str
    notes: str = ""


class MigrationPlan(BaseModel):
    source_type: str
    target_type: str
    recommended_strategy: str
    rationale: list[str] = Field(default_factory=list)
    generated_targets: list[str] = Field(default_factory=list)
    kmp_plan: KMPPlan = Field(default_factory=KMPPlan)
    file_mappings: list[FileMapping] = Field(default_factory=list)
    unsupported_features: list[str] = Field(default_factory=list)
    human_intervention_items: list[str] = Field(default_factory=list)
    confidence_score: float = Field(default=0.5, ge=0.0, le=1.0)
