from pydantic import BaseModel, Field


class GeneratedFile(BaseModel):
    path: str
    purpose: str
    manual_review_required: bool = False


class GeneratedRepoManifest(BaseModel):
    generator: str
    target_type: str
    files: list[GeneratedFile] = Field(default_factory=list)


class ParityReport(BaseModel):
    screen_coverage: float = Field(ge=0.0, le=1.0)
    model_coverage: float = Field(ge=0.0, le=1.0)
    api_stub_coverage: float = Field(ge=0.0, le=1.0)
    navigation_coverage: float = Field(ge=0.0, le=1.0)
    manual_risk_score: float = Field(ge=0.0, le=1.0)
    missing_items: list[str] = Field(default_factory=list)


class HumanInterventionItem(BaseModel):
    title: str
    category: str = "Generated code review"
    reason: str
    source_evidence: list[str] = Field(default_factory=list)
    affected_file: str = "unknown"
    suggested_fix: str
    priority: str = "medium"
    blocking: bool = False


class HumanInterventionReport(BaseModel):
    items: list[str] = Field(default_factory=list)
    detailed_items: list[HumanInterventionItem] = Field(default_factory=list)
    unsupported_features: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class EnhancedReports(BaseModel):
    migration_report_md: str = Field(min_length=1)
    human_intervention_report_md: str = Field(min_length=1)
